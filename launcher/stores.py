"""Which game stores are on this PC, and how the launcher works with each.

A store app counts as installed when Windows knows its link type (steam://, battlenet:// ...):
every store registers one when it's installed, so this works the same on any PC. The Xbox app
is a Store package instead, found by its package folder.
"""
import os
import re
import shlex
import winreg

from . import scanners

XBOX_PACKAGE = 'Microsoft.GamingApp_8wekyb3d8bbwe'

# scanned: the launcher lists the store's installed games by itself.
# owned:   the Game Management page can list owned games that aren't installed.
STORES = [
    {'id': 'steam', 'name': 'Steam', 'protocols': ['steam'], 'scanned': True, 'owned': True},
    {'id': 'epic', 'name': 'Epic Games', 'protocols': ['com.epicgames.launcher'], 'scanned': True, 'owned': True},
    {'id': 'gog', 'name': 'GOG Galaxy', 'protocols': ['goggalaxy'], 'scanned': True, 'owned': True},
    {'id': 'xbox', 'name': 'Xbox app', 'protocols': [], 'scanned': True, 'owned': False},
    {'id': 'battlenet', 'name': 'Battle.net', 'protocols': ['battlenet'], 'scanned': False, 'owned': False},
    {'id': 'ea', 'name': 'EA app', 'protocols': ['origin2', 'link2ea'], 'scanned': False, 'owned': False},
    {'id': 'ubisoft', 'name': 'Ubisoft Connect', 'protocols': ['uplay'], 'scanned': False, 'owned': False},
    {'id': 'rockstar', 'name': 'Rockstar Games Launcher', 'protocols': ['rockstar'], 'scanned': False, 'owned': False},
]
BY_ID = {s['id']: s for s in STORES}
# Games added from this PC that sit in a store's usual folders count towards that store.
FOLDER_HINTS = {
    'battlenet': re.compile(r'[\\/](blizzard|battle\.net)( games)?[\\/]', re.I),
    'ea': re.compile(r'[\\/](ea games|ea|electronic arts|origin games)[\\/]', re.I),
    'ubisoft': re.compile(r'[\\/]ubisoft( games)?[\\/]', re.I),
    'rockstar': re.compile(r'[\\/]rockstar( games)?[\\/]', re.I),
}


def store_of(game):
    """The store a game belongs to: its source, or for games added by hand, the store whose folder it's in."""
    if game['source'] != 'custom':
        return game['source']
    path = os.path.join(game.get('install_dir') or '', '')
    return next((sid for sid, rx in FOLDER_HINTS.items() if rx.search(path)), 'custom')


def _protocol_exe(proto):
    """The program Windows runs for proto:// links, or None if nothing handles them."""
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, proto + r'\shell\open\command') as k:
            cmd = winreg.QueryValueEx(k, '')[0]
    except OSError:
        return None
    m = re.match(r'\s*"([^"]+)"', cmd)
    exe = m.group(1) if m else (shlex.split(cmd, posix=False) or [''])[0]
    if not m:  # unquoted paths with spaces: take everything up to ".exe"
        m2 = re.match(r'\s*(.+?\.exe)\b', cmd, re.I)
        exe = m2.group(1) if m2 else exe
    return exe if exe and os.path.isfile(exe) else None


def _xbox_installed():
    return os.path.isdir(os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Packages', XBOX_PACKAGE))


def app_path(store_id):
    """Path (or shell: target) that opens the store app, or None if it isn't installed."""
    if store_id == 'xbox':
        return f'shell:AppsFolder\\{XBOX_PACKAGE}!Microsoft.Xbox.App' if _xbox_installed() else None
    for proto in BY_ID[store_id]['protocols']:
        exe = _protocol_exe(proto)
        if exe:
            return exe
    return None


def status(games, disabled):
    """One entry per store: installed?, on?, and how many of its games are in the library."""
    counts = {}
    for g in games:
        sid = store_of(g)
        counts[sid] = counts.get(sid, 0) + 1
    out = []
    for s in STORES:
        installed = app_path(s['id']) is not None
        if s['id'] == 'gog' and not installed:
            installed = bool(scanners.scan_gog())  # GOG games can be installed without Galaxy
        out.append({
            'id': s['id'], 'name': s['name'], 'installed': installed, 'on': s['id'] not in disabled,
            'scanned': s['scanned'], 'owned': s['owned'], 'games': counts.get(s['id'], 0),
        })
    return out


def open_app(store_id):
    target = app_path(store_id)
    if not target:
        return False
    os.startfile(target)
    return True
