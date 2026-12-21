"""Games the user owns in a store but hasn't installed, read from each store's own local files.

- Epic: the launcher's catalog cache (ProgramData/Epic/.../Catalog/catcache.bin, base64 JSON).
- GOG: GOG Galaxy's database (ProgramData/GOG.com/Galaxy/storage/galaxy-2.0.db).
- Steam: Steam keeps no readable list of owned apps, but it caches library artwork for each one
  (appcache/librarycache/<appid>) and per-user state (userdata/<id>/config). Those app ids are
  looked up once on Steam's store API for their name and type (game vs DLC, tool, demo...),
  and the answers are kept in data/steam_apps.json.
- Xbox app, Battle.net, EA and Ubisoft don't keep an owned-games list on disk, so they are not covered.
"""
import base64
import html
import glob
import json
import logging
import os
import re
import sqlite3
import time
import urllib.parse

from . import artwork, installers, scanners, vdf

log = logging.getLogger('launcher.owned')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STEAM_CACHE = os.path.join(ROOT, 'data', 'steam_apps.json')
PROGRAMDATA = os.environ.get('PROGRAMDATA', r'C:\ProgramData')
RETRY_UNKNOWN = 7 * 24 * 3600  # Steam ids the store didn't know: ask again after a week

# Not games: extras, add-ons and test builds that stores list alongside them.
SKIP_NAME = re.compile(
    r'goodies|soundtrack|\bost\b|artbook|art book|bonus content|upgrade|season pass|\bdlc\b|'
    r'\bbeta$|experimental|playtest|dedicated server|\bdemo\b|\bsdk\b|redistributable|benchmark|starter access|'
    r'mod tools|resolution pack|\(retired\)|\btest server\b|public test',
    re.I)


def _clean(text):
    text = html.unescape(re.sub(r'<[^>]+>', ' ', text or ''))
    return re.sub(r'\s+', ' ', text).strip()


QUESTION = re.compile(r"^(who|what|where|when|why|how|is|are|am|do|does|did|can|could|will|would|should|shall|"
                      r"may|have|has|was|were|which|whose|ever|anybody|anyone|somebody|someone)\b", re.I)


def _fix_marks(title):
    """Epic's catalog cache stores ™ and ® as '?' ('LEGO? Batman? 2', 'Darkest Dungeon?').
    The original symbol is lost, so drop it: a '?' glued to a word and followed by a space or
    punctuation is never a real question mark. A trailing one is kept only when the title reads
    like a question ('Who's Your Daddy?')."""
    title = re.sub(r'(?<=[\w\'’)])\?(?=[\s:,.\-–—/)]|$)', lambda m: '\0', title)
    if title.endswith('\0') and QUESTION.match(title):
        title = title[:-1] + '?'
    return re.sub(r'\s+', ' ', title.replace('\0', '')).strip()


def _norm(name):
    return artwork._norm(re.sub(r'[™®©]', '', name or ''))


# ---------------------------------------------------------------- Epic
def epic(installed_ids):
    items = scanners.epic_catalog().values()
    out = []
    for it in items:
        cats = {c.get('path') for c in it.get('categories', [])}
        if 'games' not in cats or (it.get('mainGameItem') or {}).get('id'):
            continue  # software, engines, DLC
        apps = [r.get('appId') for r in it.get('releaseInfo', []) if r.get('appId')]
        title = _fix_marks(it.get('title') or '')
        if not apps or SKIP_NAME.search(title) or any(f'epic:{a}' in installed_ids for a in apps):
            continue
        imgs = {k.get('type'): k.get('url') for k in it.get('keyImages', [])}
        ns, cid = it.get('namespace'), it.get('id')
        out.append({
            'name': title,
            'source': 'epic',
            'store_id': f'epic:{apps[0]}',
            'portrait': imgs.get('DieselGameBoxTall') or imgs.get('Thumbnail'),
            'wide': imgs.get('DieselGameBox'),
            'install': scanners._epic_uri(ns, cid, apps[0], 'install'),
            'hint': {'description': _clean(it.get('description')) if _fix_marks(it.get('description') or '') != title else '',
                     'developer': it.get('developer') or ''},
        })
    return out


# ---------------------------------------------------------------- GOG Galaxy
def gog(installed_ids):
    path = os.path.join(PROGRAMDATA, 'GOG.com', 'Galaxy', 'storage', 'galaxy-2.0.db')
    if not os.path.exists(path):
        return []
    try:
        db = sqlite3.connect(f'file:{path}?mode=ro', uri=True, timeout=2)
    except sqlite3.Error:
        return []
    try:
        installed = {str(r[0]) for r in db.execute('select productId from InstalledProducts')}
        rows = db.execute(
            "select gp.releaseKey, t.type, gp.value from GamePieces gp "
            "join GamePieceTypes t on t.id = gp.gamePieceTypeId "
            "where t.type in ('title', 'originalImages') and gp.releaseKey in (select releaseKey from LibraryReleases)"
        ).fetchall()
    except sqlite3.Error as e:
        log.warning('GOG Galaxy database: %s', e)
        return []
    finally:
        db.close()
    pieces = {}
    for key, kind, value in rows:
        try:
            pieces.setdefault(key, {})[kind] = json.loads(value)
        except ValueError:
            pass
    out = []
    for key, p in pieces.items():
        if not key.startswith('gog_'):
            continue  # other stores linked into Galaxy are read from those stores directly
        gid = key[4:]
        title = (p.get('title') or {}).get('title') or ''
        imgs = p.get('originalImages') or {}
        if gid in installed or f'gog:{gid}' in installed_ids or not title or SKIP_NAME.search(title):
            continue
        if not imgs.get('verticalCover'):
            continue  # extras and upgrades have no box art
        out.append({
            'name': title,
            'source': 'gog',
            'store_id': f'gog:{gid}',
            'portrait': imgs.get('verticalCover'),
            'wide': imgs.get('background'),
            'install': f'goggalaxy://openGameView/{key}',
            'hint': {'gog_id': gid},
        })
    return out


# ---------------------------------------------------------------- Steam
def _steam_ids():
    root = scanners.steam_root()
    if not root:
        return set()
    ids = set()
    cache = os.path.join(root, 'appcache', 'librarycache')
    if os.path.isdir(cache):
        ids |= {x for x in os.listdir(cache) if x.isdigit()}
    for user in glob.glob(os.path.join(root, 'userdata', '*', 'config')):
        lc = os.path.join(user, 'librarycache')
        if os.path.isdir(lc):
            ids |= {x[:-5] for x in os.listdir(lc) if x.endswith('.json') and x[:-5].isdigit()}
        try:
            apps = vdf.load(os.path.join(user, 'localconfig.vdf'))['UserLocalConfigStore']['Software']['Valve']['Steam']['apps']
            ids |= {k for k in apps if k.isdigit()}
        except (OSError, KeyError, TypeError, ValueError):
            pass
    return ids


def _steam_lookup(ids, cache):
    """Fill cache[appid] = {name, type, portrait, wide, t} for ids not known yet, 100 per request."""
    now = time.time()
    todo = [i for i in ids if i not in cache or (cache[i].get('type') is None and now - cache[i].get('t', 0) > RETRY_UNKNOWN)]
    for n in range(0, len(todo), 100):
        batch = todo[n:n + 100]
        q = json.dumps({'ids': [{'appid': int(i)} for i in batch], 'context': {'country_code': 'US'},
                        'data_request': {'include_assets': True}})
        res = artwork._get_json('https://api.steampowered.com/IStoreBrowseService/GetItems/v1/?input_json=' + urllib.parse.quote(q))
        if res is None:
            log.warning('Steam store lookup failed; will retry next time')
            return
        found = {}
        for it in (res.get('response') or {}).get('store_items') or []:
            if it.get('appid'):
                found[str(it['appid'])] = it
        for i in batch:
            it = found.get(i)
            if not it or it.get('success') != 1:
                cache[i] = {'type': None, 't': now}
                continue
            assets = it.get('assets') or {}
            fmt = assets.get('asset_url_format')
            url = lambda *fields: next(('https://shared.cloudflare.steamstatic.com/store_item_assets/' + fmt.replace('${FILENAME}', assets[f])
                                        for f in fields if fmt and assets.get(f)), None)
            cache[i] = {
                'name': it.get('name') or '', 'type': it.get('type'), 't': now,
                'portrait': url('library_capsule_2x', 'library_capsule'),
                'wide': url('library_hero', 'header'),
            }


def steam(installed_ids):
    ids = {i for i in _steam_ids() if f'steam:{i}' not in installed_ids and i not in scanners.STEAM_SKIP_IDS}
    if not ids:
        return []
    try:
        with open(STEAM_CACHE, encoding='utf-8') as f:
            cache = json.load(f)
    except (OSError, ValueError):
        cache = {}
    _steam_lookup(ids, cache)
    try:
        os.makedirs(os.path.dirname(STEAM_CACHE), exist_ok=True)
        with open(STEAM_CACHE + '.tmp', 'w', encoding='utf-8') as f:
            json.dump(cache, f)
        os.replace(STEAM_CACHE + '.tmp', STEAM_CACHE)
    except OSError:
        pass
    out = []
    for i in ids:
        c = cache.get(i) or {}
        name = c.get('name') or ''
        if c.get('type') != 0 or not name or scanners.STEAM_SKIP_NAME.search(name) or SKIP_NAME.search(name):
            continue  # type 0 = game; DLC, demos, tools, videos and unknown ids are left out
        out.append({
            'name': name,
            'source': 'steam',
            'store_id': f'steam:{i}',
            'portrait': c.get('portrait') or f'https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{i}/library_600x900.jpg',
            'wide': c.get('wide'),
            'install': f'steam://install/{i}',
            'hint': {'steam_appid': i},
        })
    return out


# ---------------------------------------------------------------- all stores
def local(folders):
    """Game installers in the user's own folders, shaped like a store's owned games."""
    return [{'name': f['name'], 'source': 'local', 'store_id': f'local:{scanners.slug(f["name"])}',
             'portrait': None, 'wide': None, 'install': f['path'], 'hint': {}}
            for f in installers.scan(folders)]


def scan(installed_games, stores_off=(), installer_folders=()):
    """One entry per game, merged across stores: {id, name, stores: [{source, install}], portrait, wide}.
    Games already in the library (by store id or by name) are left out. Installers found in the
    user's folders count as one more store, 'local'."""
    installed_ids = {g['id'] for g in installed_games}
    installed_names = {_norm(g['name']) for g in installed_games}
    found = []
    for fn in (steam, epic, gog):
        if fn.__name__ in stores_off:
            continue
        try:
            found.extend(fn(installed_ids))
        except Exception:  # one broken store shouldn't hide the others
            log.exception('owned games: %s failed', fn.__name__)
    if installer_folders:
        try:
            found.extend(local(installer_folders))
        except Exception:
            log.exception('owned games: installer folders failed')
    merged = {}
    for f in sorted(found, key=lambda x: ('steam', 'epic', 'gog', 'local').index(x['source'])):
        key = _norm(f['name'])
        if not key or key in installed_names:
            continue
        m = merged.get(key)
        if not m:
            m = merged[key] = {'id': f['store_id'], 'name': re.sub(r'[™®©]', '', f['name']).strip(),
                               'portrait': f['portrait'], 'wide': f['wide'], 'stores': [], 'art_hint': {}}
        if f['source'] not in [s['source'] for s in m['stores']]:
            m['stores'].append({'source': f['source'], 'install': f['install']})
        for k, v in f['hint'].items():
            if v:
                m['art_hint'].setdefault(k, v)
        m['portrait'] = m['portrait'] or f['portrait']
        m['wide'] = m['wide'] or f['wide']
    return sorted(merged.values(), key=lambda m: m['name'].lower())
