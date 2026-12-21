"""Game details for the home screen: description, genres, developer, year, score, features.

Sources: Steam store appdetails (Steam games, or anything matched to a Steam app id
by the artwork lookup), then GOG gamesdb for GOG games. Cached in ui/cache/meta.json.
"""
import html
import json
import os
import re
import threading
import time

from . import artwork

PATH = os.path.join(artwork.ROOT, 'ui', 'cache', 'meta.json')
RETRY_AFTER = 7 * 24 * 3600
_lock = threading.Lock()  # the library and the Game Management page can both be fetching

# Steam category ids worth surfacing on a TV
CAT_LABELS = {
    28: 'Full controller support', 18: 'Partial controller support',
    2: 'Single-player', 1: 'Multiplayer', 9: 'Co-op', 38: 'Online co-op',
    39: 'Local co-op', 24: 'Split screen', 78: 'Adjustable difficulty',
}


def _load():
    try:
        with open(PATH, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save(data):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=1, ensure_ascii=False)


def _clean(text):
    text = html.unescape(re.sub(r'<[^>]+>', ' ', text or ''))
    return re.sub(r'\s+', ' ', text).strip()


def _from_steam(appid):
    res = artwork._get_json(f'https://store.steampowered.com/api/appdetails?appids={appid}&l=english&cc=us')
    d = ((res or {}).get(str(appid)) or {}).get('data')
    if not d:
        return None
    year = re.search(r'(\d{4})', (d.get('release_date') or {}).get('date', ''))
    cats = [c.get('id') for c in d.get('categories', [])]
    features = [CAT_LABELS[c] for c in CAT_LABELS if c in cats]  # keep our preferred order
    if 'Full controller support' in features and 'Partial controller support' in features:
        features.remove('Partial controller support')
    if any(f in features for f in ('Online co-op', 'Local co-op')) and 'Co-op' in features:
        features.remove('Co-op')
    return {
        'description': _clean(d.get('short_description')),
        'genres': [g['description'] for g in d.get('genres', [])][:3],
        'developer': (d.get('developers') or [''])[0],
        'year': year.group(1) if year else '',
        'metacritic': (d.get('metacritic') or {}).get('score'),
        'features': features,
    }


def _from_gog(gog_id):
    res = artwork._get_json(f'https://gamesdb.gog.com/platforms/gog/external_releases/{gog_id}')
    g = (res or {}).get('game') or {}
    if not g:
        return None
    loc = lambda v: (v or {}).get('en-US') or (v or {}).get('*') or ''
    summary = _clean(loc(g.get('summary')))
    if len(summary) > 320:  # GOG summaries run long; cut at a sentence
        cut = summary[:320].rfind('. ')
        summary = summary[:cut + 1] if cut > 120 else summary[:317] + '…'
    rating = g.get('aggregated_rating')
    return {
        'description': summary,
        'genres': [loc(x.get('name')) for x in g.get('genres') or []][:3],
        'developer': ((g.get('developers') or [{}])[0]).get('name', ''),
        'year': (g.get('first_release_date') or '')[:4],
        'metacritic': round(rating) if rating else None,
        'features': [],
    }


def get(game_id):
    return _load().get(game_id, {}).get('data')


def all_cached():
    return {gid: v['data'] for gid, v in _load().items() if v.get('data')}


def fetch_all(games, on_update, force=False, pace=0.3, stop=None):
    cache = _load()
    for game in games:
        if stop and stop():
            return
        gid = game['id']
        entry = cache.get(gid, {})
        if entry.get('data') and not force:
            continue
        if not force and time.time() - entry.get('checked', 0) < RETRY_AFTER:
            continue
        hint = game.get('art_hint', {})
        pinned = artwork.pinned_appid(gid)
        if pinned:  # picked by the user with "Fix artwork & details"
            hint = {'steam_appid': pinned}
        appid = hint.get('steam_appid') or artwork.known_appid(gid)
        data = None
        if hint.get('gog_id'):
            data = _from_gog(hint['gog_id'])
        if not data or not data['description']:
            appid = appid or artwork.steam_search(game['name'])
            if appid:
                data = _from_steam(appid) or data
                if data and not data.get('steam_appid'):
                    data['steam_appid'] = str(appid)  # lets the UI show Steam box art for games with none
        if not data and hint.get('description'):  # the store's own blurb, when nothing better turned up
            desc = hint['description']
            if len(desc) > 320:
                cut = desc[:320].rfind('. ')
                desc = desc[:cut + 1] if cut > 120 else desc[:317] + '…'
            data = {'description': desc, 'genres': [], 'developer': hint.get('developer', ''),
                    'year': '', 'metacritic': None, 'features': []}
        cache[gid] = {'checked': time.time(), 'data': data}
        with _lock:  # merge into the file as it is now, so a parallel fetch's entries survive
            current = _load()
            current[gid] = cache[gid]
            _save(current)
        if data:
            on_update(gid, data)
        time.sleep(pace)  # be gentle with the store API
