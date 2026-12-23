"""Find, download and cache artwork for games.

Order of preference per image kind:
  1. User overrides in ./art  (named <game-id>_<kind>.* or <name-slug>_<kind>.*)
  2. Steam's local library cache (Steam games)
  3. GOG gamesdb (GOG games)
  4. GOG gamesdb by Battle.net product code (Blizzard games, which aren't on Steam)
  5. Steam, via app id or a Steam store name search (works for most Epic/GOG/custom games too):
     the classic CDN file names first, then the store API's asset list for newer games,
     whose images live under hashed paths
     and GOG gamesdb's copy of the Steam entry (it often has the logo Steam's API hides)
  6. Microsoft Store catalog, by name (Xbox / Game Pass titles and most big releases)
Everything is copied into ui/cache/art so the UI can load it with a relative URL.
"""
import json
import os
import re
import shutil
import struct
import time
import urllib.error
import urllib.parse
import urllib.request

from .scanners import slug, steam_local_art

KINDS = ('portrait', 'hero', 'logo', 'header')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, 'ui', 'cache', 'art')
OVERRIDES = os.path.join(ROOT, 'art')
INDEX = os.path.join(ROOT, 'ui', 'cache', 'art_index.json')
RETRY_AFTER = 7 * 24 * 3600
LOOKUP_VERSION = 5 # bump when the lookup gets new sources, so games that came up empty are retried
UA = {'User-Agent': 'console-launcher/1.0'}

STEAM_CDNS = (
    'https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{id}/{file}',
    'https://cdn.cloudflare.steamstatic.com/steam/apps/{id}/{file}',
)
STEAM_FILES = {
    'portrait': ('library_600x900_2x.jpg', 'library_600x900.jpg'),
    'hero': ('library_hero.jpg',),
    'logo': ('logo.png',),
    'header': ('header.jpg',),
}


def _safe(game_id):
    return re.sub(r'[^A-Za-z0-9_-]+', '_', game_id)


def _cached(game_id):
    out = {}
    base = _safe(game_id)
    for kind in KINDS:
        for ext in ('jpg', 'png', 'webp'):
            p = os.path.join(CACHE, f'{base}_{kind}.{ext}')
            if os.path.exists(p):
                out[kind] = f'cache/art/{base}_{kind}.{ext}?v={int(os.path.getmtime(p))}'
                break
    return out


def urls_for(game):
    """Cached art URLs for a game (no network)."""
    return _cached(game['id'])


PNG_SIG = bytes.fromhex('89504e470d0a1a0a')
JPEG_SIG = bytes.fromhex('ffd8')


def _image_info(data):
    """(width, height, has_alpha) from PNG / JPEG / WebP bytes, or None. No imaging library needed."""
    try:
        if data[:8] == PNG_SIG:
            w, h = struct.unpack('>II', data[16:24])
            return w, h, data[25] in (4, 6) or b'tRNS' in data[:4096]
        if data[:2] == JPEG_SIG:
            i = 2
            while i < len(data) - 9:
                if data[i] != 0xFF:
                    i += 1
                    continue
                marker = data[i + 1]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    h, w = struct.unpack('>HH', data[i + 5:i + 9])
                    return w, h, False
                if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                    i += 2
                    continue
                i += 2 + struct.unpack('>H', data[i + 2:i + 4])[0]
        if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
            if data[12:16] == b'VP8X':
                w = int.from_bytes(data[24:27], 'little') + 1
                h = int.from_bytes(data[27:30], 'little') + 1
                return w, h, bool(data[20] & 0x10)
            if data[12:16] == b'VP8 ':
                w, h = struct.unpack('<HH', data[26:30])
                return w & 0x3FFF, h & 0x3FFF, False
    except (struct.error, IndexError):
        pass
    return None


def suits(kind, data, strict=True):
    """Is this image right for the slot? Stores label art loosely, so check before trusting it.
    strict=False relaxes only the size, for old games whose only box art is small."""
    info = _image_info(data)
    if not info:
        return False
    w, h, alpha = info
    if not w or not h:
        return False
    ratio = w / h
    if kind == 'portrait':
        return 0.6 <= ratio <= 0.8 and w >= (300 if strict else 150)
    if kind in ('hero', 'header'):
        return ratio >= 1.3 and w >= (400 if strict else 200)
    if kind == 'logo':
        return alpha and ratio >= 1.2
    return True


_spares = {}  # (game_id, kind) -> (pixels, data, ext): best small image, used only if nothing sharper turns up


def _accept(game_id, kind, data, ext):
    """True if the image is good enough to store now; otherwise keep it as a spare if it would do at a pinch."""
    if not data:
        return False
    if suits(kind, data):
        return True
    if suits(kind, data, strict=False):
        w, h, _ = _image_info(data)
        best = _spares.get((game_id, kind))
        if not best or w * h > best[0]:
            _spares[(game_id, kind)] = (w * h, data, ext)
    return False


def _use_spares(game_id, missing):
    for kind in list(missing):
        spare = _spares.pop((game_id, kind), None)
        if spare:
            _store(game_id, kind, data=spare[1], ext=spare[2])
            missing.discard(kind)
    for key in [k for k in _spares if k[0] == game_id]:
        del _spares[key]


def _store(game_id, kind, src_path=None, data=None, ext=None):
    os.makedirs(CACHE, exist_ok=True)
    ext = ext or os.path.splitext(src_path)[1].lstrip('.').lower() or 'jpg'
    ext = 'jpg' if ext == 'jpeg' else ext
    base = _safe(game_id)
    for old in ('jpg', 'png', 'webp'):  # one file per kind
        p = os.path.join(CACHE, f'{base}_{kind}.{old}')
        if os.path.exists(p):
            os.remove(p)
    dest = os.path.join(CACHE, f'{base}_{kind}.{ext}')
    if src_path:
        shutil.copyfile(src_path, dest)
    else:
        with open(dest, 'wb') as f:
            f.write(data)


def _get(url, timeout=8):
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            if r.status == 200:
                return r.read()
    except Exception:
        pass
    return None


def _get_json(url):
    data = _get(url)
    try:
        return json.loads(data) if data else None
    except ValueError:
        return None


def _norm(name):
    name = re.sub(r'[™®©]', '', name.lower())
    name = re.sub(r'\b(the|edition|special|definitive|goty|game of the year)\b', '', name)
    return re.sub(r'[^a-z0-9]', '', name)


def steam_search(name):
    """Best-guess Steam app id for a game name, or None.

    Steam's search chokes on some punctuation ("1 + 2"), so progressively simpler
    queries are tried; a result is only accepted if its name closely matches.
    """
    clean = re.sub(r'[™®©]', '', name).strip()
    queries = [clean,
               re.sub(r'\s+', ' ', re.sub(r"[^\w\s']", ' ', clean)).strip(),
               re.split(r'\s*[:\-–(]\s*|\s+\d', clean)[0].strip()]
    target = _norm(name)
    for q in dict.fromkeys(q for q in queries if len(q) >= 3):
        res = _get_json('https://store.steampowered.com/api/storesearch/?term='
                        + urllib.parse.quote(q) + '&cc=us&l=en')
        items = (res or {}).get('items', [])
        for it in items:
            if _norm(it.get('name', '')) == target:
                return str(it['id'])
        for it in items[:3]:
            n = _norm(it.get('name', ''))
            if n and (n.startswith(target) or target.startswith(n)) and abs(len(n) - len(target)) <= 6:
                return str(it['id'])
    return None


def steam_candidates(name, limit=8):
    """Steam games whose name looks like this one: [{appid, name}], best matches first."""
    from .installers import _expand  # FF7 -> Final Fantasy VII, GTA V -> Grand Theft Auto V
    clean = _expand(re.sub(r'[™®©]', '', name).strip())
    queries = [clean, re.sub(r'\s+', ' ', re.sub(r"[^\w\s']", ' ', clean)).strip(),
               re.split(r'\s*[:\-–(]\s*', clean)[0].strip()]
    out, seen = [], set()
    for q in dict.fromkeys(q for q in queries if len(q) >= 2):
        res = _get_json('https://store.steampowered.com/api/storesearch/?term=' + urllib.parse.quote(q) + '&cc=us&l=en')
        for it in (res or {}).get('items', []):
            appid = str(it.get('id'))
            if appid not in seen and it.get('type', 'app') == 'app':
                seen.add(appid)
                out.append({'appid': appid, 'name': it.get('name', '')})
        if len(out) >= limit:
            break
    target = _norm(clean)
    extra = re.compile(r'soundtrack|\bost\b|\bdemo\b|artbook|\bdlc\b|season pass|redkit|gamepack|playtest|\bkit\b|costume|upgrade|bundle|\bpack\b', re.I)
    out.sort(key=lambda c: (_norm(c['name']) != target, bool(extra.search(c['name']))))  # exact name first, extras last
    return out[:limit]


def pinned_appid(game_id):
    """The Steam game the user picked for this game with "Fix artwork & details", if any."""
    return _load_index().get(game_id, {}).get('pinned')


def current_appid(game_id):
    e = _load_index().get(game_id, {})
    return e.get('pinned') or e.get('steam_appid')


def reset(game_id, appid=None):
    """Forget a game's art (user overrides are copied back in on the next fetch) and,
    with appid, tie it to that Steam game from now on."""
    base = _safe(game_id) + '_'
    if os.path.isdir(CACHE):
        for f in os.listdir(CACHE):
            if f.startswith(base) and f[len(base):].split('.')[0] in KINDS:
                try:
                    os.remove(os.path.join(CACHE, f))
                except OSError:
                    pass
    idx = _load_index()
    entry = {k: v for k, v in idx.get(game_id, {}).items() if k not in ('checked', 'ms_store')}
    if appid:
        entry['pinned'] = entry['steam_appid'] = str(appid)
    idx[game_id] = entry
    _save_index(idx)


def _from_steam_cdn(game_id, appid, missing):
    for kind in list(missing):
        for file in STEAM_FILES[kind]:
            data = None
            for tpl in STEAM_CDNS:
                data = _get(tpl.format(id=appid, file=file))
                if data:
                    break
            if _accept(game_id, kind, data, file.rsplit('.', 1)[1]):
                _store(game_id, kind, data=data, ext=file.rsplit('.', 1)[1])
                missing.discard(kind)
                break
    if 'header' in missing:
        det = _get_json(f'https://store.steampowered.com/api/appdetails?appids={appid}&filters=basic')
        url = (((det or {}).get(appid) or {}).get('data') or {}).get('header_image')
        data = _get(url) if url else None
        if _accept(game_id, 'header', data, 'jpg'):
            _store(game_id, 'header', data=data, ext='jpg')
            missing.discard('header')


def steam_portrait(game_id, appid):
    """Download a game's Steam box art into the cache; its URL, or None. Newer apps only have hashed paths."""
    if _cached(game_id).get('portrait'):
        return _cached(game_id)['portrait']
    missing = {'portrait'}
    _from_steam_cdn(game_id, appid, missing)
    if missing:
        _from_steam_assets(game_id, appid, missing)
    return _cached(game_id).get('portrait')


# ---------------------------------------------------------------- SteamGridDB (optional)
# A community art site with logos, box art and backgrounds for nearly every game. Used last, for
# whatever the other sources couldn't provide, and only once the user has pasted in their own free
# API key (steamgriddb.com > Preferences > API); main.py sets it here.
SGDB = 'https://www.steamgriddb.com/api/v2'
SGDB_KEY = None
SGDB_PATHS = {
    'logo': '/logos/game/{}?types=static&mimes=image/png',
    'portrait': '/grids/game/{}?dimensions=600x900&types=static',
    'hero': '/heroes/game/{}?types=static',
    'header': '/grids/game/{}?dimensions=920x430,460x215&types=static',
}


class SgdbError(Exception):
    pass


def _sgdb(path, key=None):
    req = urllib.request.Request(SGDB + path, headers={**UA, 'Authorization': f'Bearer {key or SGDB_KEY}'})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise SgdbError("SteamGridDB didn't accept the API key.")
        if e.code == 404:
            return None
        raise SgdbError(f'SteamGridDB answered with error {e.code}.')
    except (OSError, ValueError):
        raise SgdbError("Couldn't reach SteamGridDB.")


def sgdb_check(key):
    """Raises SgdbError unless the key works."""
    res = _sgdb('/search/autocomplete/portal', key)
    if not (res or {}).get('success'):
        raise SgdbError("SteamGridDB didn't accept the API key.")


def _sgdb_game(name, appid):
    if appid:
        res = _sgdb(f'/games/steam/{appid}')
        if (res or {}).get('success') and res.get('data'):
            return res['data']['id']
    res = _sgdb('/search/autocomplete/' + urllib.parse.quote(re.sub(r'[™®©]', '', name).strip()))
    found = (res or {}).get('data') or []
    target = _norm(name)
    exact = [g for g in found if _norm(g.get('name', '')) == target]
    return (exact or found or [{}])[0].get('id')


def _from_sgdb(game_id, name, appid, missing):
    if not SGDB_KEY or not (missing & set(SGDB_PATHS)):
        return
    try:
        sid = _sgdb_game(name, appid)
        if not sid:
            return
        for kind in [k for k in SGDB_PATHS if k in missing]:
            res = _sgdb(SGDB_PATHS[kind].format(sid))
            for item in ((res or {}).get('data') or [])[:4]:  # best rated first
                url = item.get('url') or ''
                ext = url.rsplit('.', 1)[-1].lower() if '.' in url else 'png'
                data = _get(url, timeout=15)
                if _accept(game_id, kind, data, 'jpg' if ext == 'jpeg' else ext):
                    _store(game_id, kind, data=data, ext='jpg' if ext == 'jpeg' else ext)
                    missing.discard(kind)
                    break
    except SgdbError:
        pass


# Battle.net product codes, as GOG Galaxy's gamesdb knows them.
BATTLENET = {
    'diabloiiresurrected': 'osi', 'diabloii': 'osi', 'diabloiii': 'diablo3', 'diabloiv': 'fen', 'diablo4': 'fen',
    'starcraftii': 's2', 'starcraft2': 's2', 'starcraft': 's1', 'starcraftremastered': 's1',
    'warcraftiii': 'w3', 'warcraftiiireforged': 'w3', 'overwatch': 'pro', 'overwatch2': 'pro',
    'hearthstone': 'wtcg', 'heroesofthestorm': 'hero', 'worldofwarcraft': 'wow',
}


def _from_steam_assets(game_id, appid, missing):
    """Newer Steam apps keep their art under hashed paths; the store API lists them."""
    q = json.dumps({'ids': [{'appid': int(appid)}], 'context': {'country_code': 'US'},
                    'data_request': {'include_assets': True}})
    res = _get_json('https://api.steampowered.com/IStoreBrowseService/GetItems/v1/?input_json=' + urllib.parse.quote(q))
    items = ((res or {}).get('response') or {}).get('store_items') or [{}]
    assets = items[0].get('assets') or {}
    fmt = assets.get('asset_url_format')
    if not fmt:
        return
    fields = {'portrait': ('library_capsule_2x', 'library_capsule'), 'hero': ('library_hero_2x', 'library_hero'),
              'header': ('header_2x', 'header'), 'logo': ('library_logo_2x', 'library_logo')}
    for kind in list(missing):
        for field in fields.get(kind, ()):
            if not assets.get(field):
                continue
            path = fmt.replace('${FILENAME}', assets[field])
            data = _get('https://shared.cloudflare.steamstatic.com/store_item_assets/' + path)
            if _accept(game_id, kind, data, assets[field].rsplit('.', 1)[-1]):
                _store(game_id, kind, data=data, ext=assets[field].rsplit('.', 1)[-1])
                missing.discard(kind)
                break


def _ms_store_search(name):
    """Best-matching Microsoft Store product id for a game name, or None."""
    res = _get_json('https://displaycatalog.mp.microsoft.com/v7.0/productFamilies/autosuggest?market=US&languages=en-US'
                    '&productFamilyNames=Games&query=' + urllib.parse.quote(re.sub(r'[™®©]', '', name)))
    products = [p for fam in (res or {}).get('Results', []) for p in fam.get('Products', [])]
    target = _norm(name)
    for p in products:  # exact title first
        if _norm(p.get('Title', '')) == target:
            return p['ProductId']
    for p in products:  # then the same game with a subtitle or edition after it,
        if p.get('Type') not in (None, 'Game'):  # like "Diablo II: Resurrected – Infernal Edition"
            continue  # DLC and add-ons
        title = re.sub(r'[™®©]', '', p.get('Title', ''))
        parts = re.split(r'(\s*[:\-–(]\s*)', title)
        prefixes = [''.join(parts[:i + 1]) for i in range(0, len(parts), 2)]
        if any(_norm(x) == target for x in prefixes):
            return p['ProductId']
    return None


def _from_ms_store(game_id, product_id, missing):
    res = _get_json(f'https://displaycatalog.mp.microsoft.com/v7.0/products?bigIds={product_id}&market=US&languages=en-US')
    try:
        images = res['Products'][0]['LocalizedProperties'][0]['Images']
    except (TypeError, KeyError, IndexError):
        return
    by_purpose = {}
    for im in images:
        by_purpose.setdefault(im.get('ImagePurpose'), im.get('Uri'))
    fields = {'portrait': ('Poster',), 'hero': ('SuperHeroArt',), 'header': ('TitledHeroArt', 'SuperHeroArt')}
    for kind in list(missing):
        for purpose in fields.get(kind, ()):
            uri = by_purpose.get(purpose)
            data = _get('https:' + uri if uri and uri.startswith('//') else uri, timeout=15) if uri else None
            ext = 'png' if data and data[:8] == PNG_SIG else 'jpg'
            if _accept(game_id, kind, data, ext):
                _store(game_id, kind, data=data, ext=ext)
                missing.discard(kind)
                break


def _from_gog(game_id, gog_id, missing, platform='gog'):
    res = _get_json(f'https://gamesdb.gog.com/platforms/{platform}/external_releases/{gog_id}')
    game = (res or {}).get('game') or {}
    fields = {'portrait': 'vertical_cover', 'hero': 'background', 'logo': 'logo', 'header': 'cover'}
    for kind, field in fields.items():
        if kind not in missing:
            continue
        fmt = (game.get(field) or {}).get('url_format')
        if not fmt:
            continue
        ext = 'png' if kind == 'logo' else 'jpg'
        data = _get(fmt.replace('{formatter}', '').replace('{ext}', ext))
        if _accept(game_id, kind, data, ext):
            _store(game_id, kind, data=data, ext=ext)
            missing.discard(kind)


def _cached_mtime(game_id, kind):
    base = _safe(game_id)
    for ext in ('jpg', 'png', 'webp'):
        p = os.path.join(CACHE, f'{base}_{kind}.{ext}')
        if os.path.exists(p):
            return os.path.getmtime(p)
    return 0


def _overrides(game, missing):
    """Copy user-supplied art into the cache when it is newer. Returns True if anything changed."""
    sources = {}
    hint = game.get('art_hint', {})
    for kind in ('portrait', 'hero', 'logo'):
        if hint.get(kind) and os.path.exists(hint[kind]):
            sources[kind] = hint[kind]
    if os.path.isdir(OVERRIDES):
        files = os.listdir(OVERRIDES)
        for kind in KINDS:
            for prefix in (_safe(game['id']).lower(), slug(game['name'])):
                hit = next((f for f in files if f.lower().startswith(f'{prefix}_{kind}.')), None)
                if hit:
                    sources[kind] = os.path.join(OVERRIDES, hit)
                    break
    changed = False
    for kind, src in sources.items():
        missing.discard(kind)
        if os.path.getmtime(src) > _cached_mtime(game['id'], kind):
            _store(game['id'], kind, src_path=src)
            changed = True
    return changed


def _load_index():
    try:
        with open(INDEX, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_index(idx):
    os.makedirs(os.path.dirname(INDEX), exist_ok=True)
    with open(INDEX, 'w', encoding='utf-8') as f:
        json.dump(idx, f, indent=1)


def known_appid(game_id):
    """Steam app id matched to a non-Steam game during the art lookup, if any."""
    return _load_index().get(game_id, {}).get('steam_appid')


def fetch_all(games, on_update, force=False):
    """Fill in missing artwork for every game. Calls on_update(game_id, urls) as art lands."""
    idx = _load_index()
    for game in games:
        gid = game['id']
        have = set(_cached(gid))
        missing = set(KINDS) - have
        before = set(missing)

        changed = _overrides(game, missing)  # always honour user overrides

        entry = idx.get(gid, {})
        recent = entry.get('v') == LOOKUP_VERSION and time.time() - entry.get('checked', 0) < RETRY_AFTER
        if missing and (force or not recent):
            hint = game.get('art_hint', {})
            if entry.get('pinned'):  # the user picked the Steam game by hand: use only that
                hint = {'steam_appid': entry['pinned']}
            appid = hint.get('steam_appid')
            if missing and hint.get('gog_id'):
                _from_gog(gid, hint['gog_id'], missing)
            bnet = None if entry.get('pinned') else BATTLENET.get(_norm(game['name']))
            if missing and bnet:
                _from_gog(gid, bnet, missing, platform='battlenet')
            if missing and not appid:
                appid = entry.get('steam_appid') or steam_search(game['name'])
            if missing and appid:
                for kind, path in steam_local_art(appid).items():  # Steam may have it cached even if not installed
                    if kind in missing:
                        _store(gid, kind, src_path=path)
                        missing.discard(kind)
            if missing and appid:
                _from_steam_cdn(gid, appid, missing)
            if missing and appid:
                _from_steam_assets(gid, appid, missing)
            if missing and appid:  # gamesdb mirrors Steam games too, and often has the logo Steam hides
                _from_gog(gid, appid, missing, platform='steam')
            if missing:
                _from_sgdb(gid, game['name'], appid, missing)
            if missing & {'portrait', 'hero', 'header'} and not entry.get('pinned'):
                product = entry.get('ms_store') or _ms_store_search(game['name'])
                if product:
                    _from_ms_store(gid, product, missing)
                    entry['ms_store'] = product
            _use_spares(gid, missing)
            idx[gid] = {**entry, 'checked': time.time(), 'steam_appid': appid, 'v': LOOKUP_VERSION}
            _save_index(idx)

        if changed or missing != before:
            on_update(gid, _cached(gid))
