"""Starting store games without stopping at the store's own window.

Blizzard games won't run from their own exe: it opens Battle.net on the game's page and waits for
Play. Battle.net takes a command that presses Play itself (Battle.net.exe --exec="launch <code>"),
so games installed through it are started that way. Battle.net still has to run, as it signs the
game in. Which game a folder holds comes from the .build.info file Battle.net keeps in it.
"""
import json
import os
import winreg

# Battle.net's product names (from .build.info, or its own list of installed games) to the codes its
# launch command takes. Games not listed here start from their exe as before.
BNET_CODES = {
    'fenris': 'Fen', 'osi': 'OSI', 'diablo3': 'D3', 'd3': 'D3', 's2': 'S2', 's1': 'S1', 'w3': 'W3',
    'wow': 'WoW', 'prometheus': 'Pro', 'pro': 'Pro', 'hs_beta': 'WTCG', 'wtcg': 'WTCG',
    'heroes': 'Hero', 'hero': 'Hero', 'anbs': 'ANBS',
}
AGGREGATE = os.path.join(os.environ.get('ProgramData', r'C:\ProgramData'), 'Battle.net', 'Agent', 'aggregate.json')


def battlenet_exe():
    paths = []
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for sub in (r'SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Battle.net',
                    r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Battle.net'):
            try:
                with winreg.OpenKey(root, sub) as k:
                    paths.append(os.path.join(winreg.QueryValueEx(k, 'InstallLocation')[0], 'Battle.net.exe'))
            except OSError:
                pass
    paths.append(os.path.join(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)'), 'Battle.net', 'Battle.net.exe'))
    return next((p for p in paths if os.path.isfile(p)), None)


def _product_from_build_info(folder):
    try:
        with open(os.path.join(folder, '.build.info'), encoding='utf-8', errors='replace') as f:
            lines = [l.rstrip('\n') for l in f if l.strip()]
    except OSError:
        return None
    if len(lines) < 2:
        return None
    head = [h.split('!')[0].lower() for h in lines[0].split('|')]
    if 'product' not in head:
        return None
    col, active = head.index('product'), head.index('active') if 'active' in head else None
    for row in lines[1:]:
        cells = row.split('|')
        if len(cells) > col and (active is None or cells[active] == '1'):
            return cells[col].strip().lower() or None
    return None


def _product_from_agent(folder):
    try:
        with open(AGGREGATE, encoding='utf-8') as f:
            installed = json.load(f).get('installed', [])
    except (OSError, ValueError):
        return None
    norm = os.path.normcase(os.path.normpath(folder))
    for g in installed:
        icon = os.path.normcase(os.path.normpath(g.get('icon_path') or ''))
        if icon.startswith(norm + os.sep):
            return (g.get('product_id') or '').lower() or None
    return None


def battlenet_code(folder):
    """The Battle.net launch code for the game installed in this folder, or None."""
    if not folder or not os.path.isdir(folder):
        return None
    product = _product_from_build_info(folder) or _product_from_agent(folder)
    return BNET_CODES.get(product) if product else None


def battlenet_spec(game):
    """A launch spec that has Battle.net start the game itself, or None if this isn't a Battle.net game."""
    code = battlenet_code(game.get('install_dir'))
    exe = code and battlenet_exe()
    if not exe:
        return None
    return {'type': 'cmd', 'target': f'"{exe}" --exec="launch {code}"', 'cwd': os.path.dirname(exe)}
