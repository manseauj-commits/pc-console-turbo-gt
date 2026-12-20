"""Discover installed games from Steam, Epic, GOG and the user's custom list."""
import glob
import json
import os
import re
import winreg

from . import vdf

# Steam entries that are tools/runtimes rather than games.
STEAM_SKIP_IDS = {'228980', '250820', '1070560', '1391110', '1628350', '1493710', '2180100'}
STEAM_SKIP_NAME = re.compile(
    r'redistributable|steamvr|proton|steam linux runtime|dedicated server|\bsdk\b|soundtrack|benchmark',
    re.I)


def _reg_value(root, path, name):
    try:
        with winreg.OpenKey(root, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def slug(text: str) -> str:
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')


# ---------------------------------------------------------------- Steam
def steam_root():
    p = _reg_value(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamPath')
    if not p:
        p = _reg_value(winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Valve\Steam', 'InstallPath')
    return os.path.normpath(p) if p and os.path.isdir(p) else None


def scan_steam():
    root = steam_root()
    if not root:
        return []
    libs = [root]
    lf = os.path.join(root, 'steamapps', 'libraryfolders.vdf')
    if os.path.exists(lf):
        data = vdf.load(lf).get('libraryfolders', {})
        for entry in data.values():
            if isinstance(entry, dict) and entry.get('path'):
                libs.append(os.path.normpath(entry['path']))

    games, seen = [], set()
    for lib in dict.fromkeys(p.lower() for p in libs):
        for acf in glob.glob(os.path.join(lib, 'steamapps', 'appmanifest_*.acf')):
            try:
                st = vdf.load(acf).get('AppState', {})
            except OSError:
                continue
            appid, name = st.get('appid'), st.get('name', '')
            if not appid or appid in seen or appid in STEAM_SKIP_IDS or STEAM_SKIP_NAME.search(name):
                continue
            try:
                if not int(st.get('StateFlags', '4')) & 4:  # 4 = fully installed
                    continue
            except ValueError:
                pass
            seen.add(appid)
            games.append({
                'id': f'steam:{appid}',
                'name': name,
                'source': 'steam',
                'install_dir': os.path.join(lib, 'steamapps', 'common', st.get('installdir', '')),
                'launch': {'type': 'uri', 'target': f'steam://rungameid/{appid}'},
                'art_hint': {'steam_appid': appid},
            })
    return games


def steam_local_art(appid):
    """Find Steam's own cached artwork for an app. Returns {kind: path}."""
    root = steam_root()
    if not root:
        return {}
    cache = os.path.join(root, 'appcache', 'librarycache')
    wanted = {
        'portrait': ['library_600x900_2x.jpg', 'library_600x900.jpg', 'library_capsule.jpg'],
        'hero': ['library_hero.jpg'],
        'logo': ['logo.png'],
        'header': ['library_header.jpg', 'header.jpg'],
    }
    found = {}
    folder = os.path.join(cache, str(appid))
    files = {}
    if os.path.isdir(folder):
        for dirpath, _, names in os.walk(folder):
            for n in names:
                files.setdefault(n.lower(), os.path.join(dirpath, n))
    for kind, names in wanted.items():
        for n in names:
            p = files.get(n) or os.path.join(cache, f'{appid}_{n}')  # older flat layout
            if os.path.exists(p):
                found[kind] = p
                break
    return found


# ---------------------------------------------------------------- Epic
def scan_epic():
    mdir = os.path.join(os.environ.get('PROGRAMDATA', r'C:\ProgramData'),
                        'Epic', 'EpicGamesLauncher', 'Data', 'Manifests')
    games = []
    for item in glob.glob(os.path.join(mdir, '*.item')):
        try:
            with open(item, encoding='utf-8') as f:
                m = json.load(f)
        except (OSError, ValueError):
            continue
        cats = m.get('AppCategories', [])
        if 'games' not in cats or m.get('bIsIncompleteInstall'):
            continue
        if m.get('MainGameAppName', m.get('AppName')) != m.get('AppName'):
            continue  # DLC
        ns, cid, app = m.get('CatalogNamespace'), m.get('CatalogItemId'), m.get('AppName')
        uri = f'com.epicgames.launcher://apps/{ns}%3A{cid}%3A{app}?action=launch&silent=true'
        games.append({
            'id': f'epic:{app}',
            'name': m.get('DisplayName', app),
            'source': 'epic',
            'install_dir': m.get('InstallLocation'),
            'launch': {'type': 'uri', 'target': uri},
            'art_hint': {},
        })
    return games


# ---------------------------------------------------------------- GOG
def scan_gog():
    games = []
    base = r'SOFTWARE\WOW6432Node\GOG.com\Games'
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base)
    except OSError:
        return games
    with root:
        i = 0
        while True:
            try:
                sub = winreg.EnumKey(root, i)
            except OSError:
                break
            i += 1
            path = f'{base}\\{sub}'
            get = lambda n: _reg_value(winreg.HKEY_LOCAL_MACHINE, path, n)
            gid, name = get('gameID') or sub, get('gameName')
            cmd, cwd = get('launchCommand') or get('exe'), get('workingDir') or get('path')
            if not name or not cmd:
                continue
            if get('dependsOn'):
                continue  # DLC
            games.append({
                'id': f'gog:{gid}',
                'name': name,
                'source': 'gog',
                'install_dir': get('path'),
                'launch': {'type': 'cmd', 'target': cmd.strip(), 'cwd': cwd},
                'art_hint': {'gog_id': gid},
            })
    return games


# ---------------------------------------------------------------- Xbox app (PC Game Pass / Microsoft Store)
def _drives():
    import string
    return [f'{d}:\\' for d in string.ascii_uppercase if os.path.exists(f'{d}:\\')]


def xbox_roots():
    """Folders the Xbox app installs games into, read from each drive's .GamingRoot file."""
    roots = []
    for drive in _drives():
        marker = os.path.join(drive, '.GamingRoot')
        try:
            with open(marker, 'rb') as f:
                raw = f.read()
        except OSError:
            continue
        # 'RGBX' + uint32 count, then NUL-separated UTF-16 relative paths
        for rel in raw[8:].decode('utf-16-le', errors='ignore').split('\x00'):
            rel = rel.strip()
            if rel and os.path.isdir(os.path.join(drive, rel)):
                roots.append(os.path.join(drive, rel))
    return roots


def package_family_name(name, publisher):
    """Windows package family name: Name_<13-char hash of the publisher>."""
    import hashlib
    digest = hashlib.sha256(publisher.encode('utf-16-le')).digest()[:8]
    bits = ''.join(f'{b:08b}' for b in digest) + '0'
    alphabet = '0123456789abcdefghjkmnpqrstvwxyz'
    return name + '_' + ''.join(alphabet[int(bits[i:i + 5], 2)] for i in range(0, 65, 5))


def read_gdk_config(path):
    """Parse a MicrosoftGame.config into (display name, AUMID) or None."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return None
    ident = root.find('Identity')
    exe = root.find('ExecutableList/Executable')
    visuals = root.find('ShellVisuals')
    if ident is None or exe is None or not exe.get('Id'):
        return None
    name = (visuals.get('DefaultDisplayName') if visuals is not None else None) or ''
    if not name or name.startswith('ms-resource:'):
        name = os.path.basename(os.path.dirname(os.path.dirname(path)))
    pfn = package_family_name(ident.get('Name'), ident.get('Publisher'))
    return name, f'{pfn}!{exe.get("Id")}'


def scan_xbox():
    games = []
    for root in xbox_roots():
        for entry in os.listdir(root):
            content = os.path.join(root, entry, 'Content')
            cfg = read_gdk_config(os.path.join(content, 'MicrosoftGame.config'))
            if not cfg:
                continue
            name, aumid = cfg
            games.append({
                'id': f'xbox:{aumid.split("_")[0]}',
                'name': name,
                'source': 'xbox',
                'install_dir': content,
                'launch': {'type': 'uri', 'target': f'shell:AppsFolder\\{aumid}'},
                'art_hint': {},
            })
    return games


# ---------------------------------------------------------------- Custom
def scan_custom(config):
    games = []
    for g in config.get('custom_games', []):
        name = g.get('name')
        if not name:
            continue
        if g.get('uri'):
            launch = {'type': 'uri', 'target': g['uri']}
        elif g.get('exe'):
            exe = g['exe']
            target = f'"{exe}" {g.get("args", "")}'.strip()
            launch = {'type': 'cmd', 'target': target, 'cwd': g.get('cwd') or os.path.dirname(exe)}
        else:
            continue
        hint = {}
        if g.get('steam_appid'):
            hint['steam_appid'] = str(g['steam_appid'])
        for kind in ('portrait', 'hero', 'logo'):
            if g.get(kind):
                hint[kind] = g[kind]
        games.append({
            'id': f'custom:{slug(name)}',
            'name': name,
            'source': 'custom',
            'install_dir': g.get('install_dir') or (os.path.dirname(g['exe']) if g.get('exe') else None),
            'launch': launch,
            'art_hint': hint,
        })
    return games


def scan_all(config):
    games = []
    for fn in (scan_steam, scan_epic, scan_gog, scan_xbox):
        try:
            games.extend(fn())
        except Exception as e:  # one broken store shouldn't kill the launcher
            print(f'[scan] {fn.__name__} failed: {e}')
    games.extend(scan_custom(config))
    return games
