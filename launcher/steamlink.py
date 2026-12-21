"""Link to the Steam account on this PC: who's signed in, their friends and what they're playing,
and Steam shortcuts that let friends see the non-Steam games you play.

- The signed-in account (id, name, avatar) comes from Steam's own files: no setup needed.
- Friends' online status needs the Steam Web API and a key the user creates for their own account
  (https://steamcommunity.com/dev/apikey). Without one, the friends Steam remembers locally are
  listed by name and avatar only.
- Steam tells friends what you play only for games it started. For any other game the launcher
  adds a Steam shortcut to steamrun.py, which starts the game the way the launcher would and keeps
  running while it plays, so Steam shows "In non-Steam game: <name>". Shortcuts it adds are
  tagged, so they can be told apart from the user's own and removed again.
"""
import json
import os
import shutil
import struct
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

from . import scanners, vdf, winsys

ID64_BASE = 76561197960265728
TAG = 'PC Console Turbo GT'
API = 'https://api.steampowered.com'
STATES = {0: 'Offline', 1: 'Online', 2: 'Busy', 3: 'Away', 4: 'Snooze', 5: 'Online', 6: 'Online'}


class SteamError(Exception):
    pass


# ---------------------------------------------------------------- signed-in account
def current_user():
    """{steamid, account_id, name, avatar_file} of the account Steam signs in with, or None."""
    root = scanners.steam_root()
    if not root:
        return None
    try:
        users = vdf.load(os.path.join(root, 'config', 'loginusers.vdf')).get('users', {})
    except OSError:
        return None
    if not users:
        return None
    sid, u = max(users.items(), key=lambda kv: (kv[1].get('MostRecent') == '1', int(kv[1].get('timestamp') or 0)))
    avatar = os.path.join(root, 'config', 'avatarcache', sid + '.png')
    return {'steamid': sid, 'account_id': int(sid) - ID64_BASE, 'name': u.get('PersonaName', ''),
            'avatar_file': avatar if os.path.exists(avatar) else None}


def _userdata(user):
    return os.path.join(scanners.steam_root() or '', 'userdata', str(user['account_id']), 'config')


def _avatar_url(h, size='medium'):
    if not h or set(h) == {'0'}:
        return None
    return f'https://avatars.steamstatic.com/{h}_{size}.jpg'


def local_friends(user):
    """People Steam remembers in this account's settings: names and avatars, no online status."""
    try:
        cfg = vdf.load(os.path.join(_userdata(user), 'localconfig.vdf'))
    except OSError:
        return []
    block = next((v for k, v in cfg.get('UserLocalConfigStore', cfg).items() if k.lower() == 'friends'), {})
    out = []
    for aid, f in block.items():
        if not aid.isdigit() or not isinstance(f, dict) or int(aid) == user['account_id'] or not f.get('name'):
            continue
        out.append({'steamid': str(int(aid) + ID64_BASE), 'name': f['name'], 'avatar': _avatar_url(f.get('avatar')),
                    'state': None, 'status': '', 'game': None})
    return sorted(out, key=lambda f: f['name'].lower())


# ---------------------------------------------------------------- Web API
def _api(path, **params):
    url = API + path + '?' + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'console-launcher/1.0'}), timeout=10) as r:
            return json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        if e.code == 403:
            raise SteamError("Steam didn't accept the API key. Check it at steamcommunity.com/dev/apikey.")
        if e.code == 401:
            raise SteamError('Your Steam friends list is private. In Steam, open your profile, Edit Profile > '
                             'Privacy Settings, and set Friends List to Public.')
        if e.code == 429:
            raise SteamError('Steam is busy. Trying again in a minute.')
        raise SteamError(f'Steam answered with error {e.code}.')
    except (urllib.error.URLError, OSError, ValueError):
        raise SteamError("Couldn't reach Steam. Check the internet connection.")


def _summaries(key, ids):
    out = {}
    for i in range(0, len(ids), 100):
        res = _api('/ISteamUser/GetPlayerSummaries/v2/', key=key, steamids=','.join(ids[i:i + 100]))
        for p in (res.get('response') or {}).get('players', []):
            out[p['steamid']] = p
    return out


def _person(p):
    state = p.get('personastate', 0)
    game = p.get('gameextrainfo') or (('a game' if p.get('gameid') else None))
    status = f'Playing {game}' if game else STATES.get(state, 'Online')
    if not game and state == 0 and p.get('lastlogoff'):
        status = 'Offline · ' + _ago(p['lastlogoff'])
    return {'steamid': p['steamid'], 'name': p.get('personaname', ''), 'avatar': p.get('avatarfull') or p.get('avatarmedium'),
            'state': 'game' if game else ('offline' if state == 0 else 'away' if state in (3, 4) else 'online'),
            'status': status, 'game': game}


def _ago(ts):
    d = time.time() - ts
    if d < 3600:
        return 'last online just now'
    if d < 86400:
        return f'last online {int(d // 3600)} h ago'
    days = int(d // 86400)
    return f'last online {days} day{"s" if days != 1 else ""} ago'


def check_key(key, steamid):
    """The signed-in player as Steam sees them, or SteamError if the key doesn't work."""
    players = _summaries(key, [steamid])
    if steamid not in players:
        raise SteamError("Steam didn't find this account with that key.")
    return _person(players[steamid])


ORDER = {'game': 0, 'online': 1, 'away': 2, 'offline': 3}


def friends(key, steamid):
    """(me, [friends]) with live status, in-game first, then online, away and offline."""
    res = _api('/ISteamUser/GetFriendList/v1/', key=key, steamid=steamid, relationship='friend')
    ids = [f['steamid'] for f in (res.get('friendslist') or {}).get('friends', [])]
    players = _summaries(key, ids + [steamid])
    me = _person(players[steamid]) if steamid in players else None
    out = [_person(players[i]) for i in ids if i in players]
    out.sort(key=lambda f: (ORDER[f['state']], f['name'].lower()))
    return me, out


# ---------------------------------------------------------------- shortcuts.vdf (binary KeyValues)
def bload(data):
    pos = 0

    def cstr():
        nonlocal pos
        end = data.index(b'\0', pos)
        s = data[pos:end].decode('utf-8', 'replace')
        pos = end + 1
        return s

    def read_map():
        nonlocal pos
        out = {}
        while True:
            t = data[pos]
            pos += 1
            if t == 8:
                return out
            k = cstr()
            if t == 0:
                out[k] = read_map()
            elif t == 1:
                out[k] = (1, cstr())
            elif t in (2, 3):
                out[k] = (t, struct.unpack_from('<I' if t == 2 else '<f', data, pos)[0])
                pos += 4
            elif t in (7, 10):
                out[k] = (t, struct.unpack_from('<Q' if t == 7 else '<q', data, pos)[0])
                pos += 8
            else:
                raise ValueError(f'unknown value type {t} at {pos}')
    return read_map()


def bdump(root):
    out = bytearray()

    def write_map(d):
        for k, v in d.items():
            key = k.encode('utf-8') + b'\0'
            if isinstance(v, dict):
                out.extend(b'\0' + key)
                write_map(v)
                continue
            t, val = v
            out.extend(bytes([t]) + key)
            if t == 1:
                out.extend(val.encode('utf-8') + b'\0')
            else:
                out.extend(struct.pack({2: '<I', 3: '<f', 7: '<Q', 10: '<q'}[t], val))
        out.append(8)
    write_map(root)
    return bytes(out)


def shortcuts_path(user):
    return os.path.join(_userdata(user), 'shortcuts.vdf')


def read_shortcuts(user):
    try:
        with open(shortcuts_path(user), 'rb') as f:
            return bload(f.read())
    except FileNotFoundError:
        return {'shortcuts': {}}


def _ours(entry):
    tags = entry.get('tags') or {}
    return any(v == (1, TAG) for v in tags.values())


def rungameid(appid):
    return (appid << 32) | 0x02000000


def existing_shortcut(user, exe):
    """The run id of a shortcut the user made themselves that starts this exe, if any."""
    if not exe:
        return None
    want = os.path.normcase(os.path.normpath(exe.strip('"')))
    for e in read_shortcuts(user).get('shortcuts', {}).values():
        if _ours(e):
            continue
        got = (e.get('Exe') or (1, ''))[1].strip().strip('"')
        if got and os.path.normcase(os.path.normpath(got)) == want:
            return rungameid(e['appid'][1])
    return None


def steam_running():
    return any(os.path.basename(p).lower() == 'steam.exe' for p in winsys.process_paths())


def _steam_exe():
    root = scanners.steam_root()
    return os.path.join(root, 'steam.exe') if root else None


def stop_steam(timeout=45):
    exe = _steam_exe()
    if not exe or not steam_running():
        return True
    subprocess.Popen([exe, '-shutdown'], creationflags=subprocess.CREATE_NO_WINDOW)
    end = time.time() + timeout
    while time.time() < end:
        time.sleep(1)
        if not steam_running():
            time.sleep(1.5)  # let it finish writing its files
            return True
    return False


def start_steam():
    exe = _steam_exe()
    if exe:
        subprocess.Popen([exe, '-silent'], creationflags=subprocess.DETACHED_PROCESS)


def sync_shortcuts(user, wanted, exe, script, backup_dir, art_for=None):
    """Make the launcher's tagged shortcuts match `wanted` ({gid: name}); the user's own are kept.
    Steam must not be running (it would write its own copy back). Returns {gid: rungameid}."""
    data = read_shortcuts(user)
    entries = list(data.get('shortcuts', {}).values())
    grid = os.path.join(_userdata(user), 'grid')
    kept, have = [], {}
    for e in entries:
        if not _ours(e):
            kept.append(e)
            continue
        gid = _gid_of(e)
        if gid in wanted:
            have[gid] = e
            kept.append(e)
        else:
            _remove_grid(grid, e['appid'][1])
    ids = {}
    for gid, name in wanted.items():
        e = have.get(gid)
        if not e:
            target = f'"{exe}"'
            appid = zlib.crc32((target + name + gid).encode('utf-8')) | 0x80000000
            e = {'appid': (2, appid), 'AppName': (1, name), 'Exe': (1, target), 'StartDir': (1, os.path.dirname(script) + os.sep),
                 'icon': (1, ''), 'ShortcutPath': (1, ''), 'LaunchOptions': (1, f'"{script}" "{gid}"'),
                 'IsHidden': (2, 0), 'AllowDesktopConfig': (2, 1), 'AllowOverlay': (2, 1), 'OpenVR': (2, 0),
                 'Devkit': (2, 0), 'DevkitGameID': (1, ''), 'DevkitOverrideAppID': (2, 0), 'LastPlayTime': (2, 0),
                 'FlatpakAppID': (1, ''), 'sortas': (1, ''), 'tags': {'0': (1, TAG)}}
            kept.append(e)
        ids[gid] = rungameid(e['appid'][1])
        if art_for:
            _copy_grid(grid, e['appid'][1], art_for(gid))
    path = shortcuts_path(user)
    if os.path.exists(path):
        os.makedirs(backup_dir, exist_ok=True)
        shutil.copy2(path, os.path.join(backup_dir, time.strftime('shortcuts-%Y%m%d-%H%M%S.vdf')))
    data['shortcuts'] = {str(i): e for i, e in enumerate(kept)}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(bdump(data))
    os.replace(tmp, path)
    return ids


def _gid_of(entry):
    opts = (entry.get('LaunchOptions') or (1, ''))[1]
    parts = opts.split('"')
    return parts[3] if len(parts) >= 4 else None


GRID = {'portrait': '{}p', 'hero': '{}_hero', 'logo': '{}_logo', 'header': '{}'}


def _copy_grid(grid, appid, files):
    """Library art for the shortcut in Steam: box art, background, logo, banner."""
    os.makedirs(grid, exist_ok=True)
    for kind, src in (files or {}).items():
        if kind in GRID and src and os.path.exists(src):
            dst = os.path.join(grid, GRID[kind].format(appid) + os.path.splitext(src)[1])
            try:
                shutil.copy2(src, dst)
            except OSError:
                pass


def _remove_grid(grid, appid):
    if not os.path.isdir(grid):
        return
    names = {GRID[k].format(appid) for k in GRID}
    for f in os.listdir(grid):
        if os.path.splitext(f)[0] in names:
            try:
                os.remove(os.path.join(grid, f))
            except OSError:
                pass
