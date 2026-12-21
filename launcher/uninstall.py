"""Uninstalling games: the right way for each store.

  Steam      steam://uninstall/<appid>   (Steam asks to confirm)
  Epic       opens the Epic launcher: it has no link that starts an uninstall
  Xbox app   opens Windows Settings > Installed apps (Store apps uninstall there)
  others     the game's own uninstaller, from the Windows list of installed programs
             (GOG, Battle.net, EA, Ubisoft and Rockstar games, and most games installed
             from an installer all register one)

Nothing is uninstalled without the store or the uninstaller asking the user first.
"""
import os
import re
import shlex
import winreg

from . import stores

UNINSTALL_KEYS = [
    (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'),
    (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'),
    (winreg.HKEY_CURRENT_USER, r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'),
]


def _norm(s):
    return re.sub(r'[^a-z0-9]', '', re.sub(r'[™®©]', '', (s or '').lower()))


def _path(p):
    return os.path.normcase(os.path.normpath(p.strip().strip('"'))) if p and p.strip() else ''


def _entries():
    for hive, base in UNINSTALL_KEYS:
        try:
            root = winreg.OpenKey(hive, base)
        except OSError:
            continue
        with root:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, i)
                except OSError:
                    break
                i += 1
                try:
                    with winreg.OpenKey(root, sub) as k:
                        def val(name):
                            try:
                                return str(winreg.QueryValueEx(k, name)[0])
                            except OSError:
                                return ''
                        cmd = val('UninstallString')
                        if cmd and not val('SystemComponent') == '1':
                            yield {'name': val('DisplayName'), 'dir': val('InstallLocation'), 'cmd': cmd}
                except OSError:
                    continue


def registry_uninstaller(game):
    """The uninstall command Windows has for this game: matched by install folder, then by name."""
    gdir, gname = _path(game.get('install_dir') or ''), _norm(game['name'])
    by_name = None
    for e in _entries():
        edir, exe = _path(e['dir']), _path(_split(e['cmd'])[0])
        # Same folder, or a folder inside the game's. Never a parent folder: a launcher installed
        # in 'Rockstar Games' would otherwise match every game next to it, and uninstall itself.
        if gdir and len(gdir) > 3 and (edir == gdir or edir.startswith(gdir + os.sep) or exe.startswith(gdir + os.sep)):
            return e['cmd']
        if gname and _norm(e['name']) == gname and not by_name:
            by_name = e['cmd']
    return by_name


def plan(game):
    """How this game would be uninstalled: {how, label} with how in steam/epic/xbox/registry, or None."""
    src = stores.store_of(game)
    if src == 'steam' and game['id'].startswith('steam:'):
        return {'how': 'steam', 'label': 'Steam asks you to confirm, then removes the game.'}
    if src == 'epic':
        return {'how': 'epic', 'label': "Opens the Epic launcher. In your library, open the game's ⋯ menu and choose Uninstall."}
    if src == 'xbox':
        return {'how': 'xbox', 'label': 'Opens Windows Settings at Installed apps. Find the game, open its ⋯ menu and choose Uninstall.'}
    if registry_uninstaller(game):
        return {'how': 'registry', 'label': "Runs the game's own uninstaller. It asks you to confirm."}
    if game.get('install_dir') and os.path.isdir(game['install_dir']):
        return {'how': 'folder', 'label': "This game has no uninstaller. Its folder opens, so you can delete it yourself."}
    return None


def _split(cmd):
    """'"C:\\x\\unins000.exe" /SILENT' -> ('C:\\x\\unins000.exe', '/SILENT')."""
    cmd = cmd.strip()
    m = re.match(r'^"([^"]+)"\s*(.*)$', cmd)
    if m:
        return m.group(1), m.group(2)
    m = re.match(r'^(.+?\.exe)\s*(.*)$', cmd, re.I)  # unquoted path with spaces
    if m:
        return m.group(1), m.group(2)
    parts = shlex.split(cmd, posix=False)
    return parts[0], ' '.join(parts[1:])


def run(game):
    p = plan(game)
    if not p:
        return False
    if p['how'] == 'steam':
        os.startfile(f"steam://uninstall/{game['id'].split(':', 1)[1]}")
    elif p['how'] == 'epic':
        return stores.open_app('epic')
    elif p['how'] == 'xbox':
        os.startfile('ms-settings:appsfeatures')
    elif p['how'] == 'folder':
        os.startfile(game['install_dir'])
    else:
        exe, args = _split(registry_uninstaller(game))
        if os.path.basename(exe).lower() == 'msiexec.exe':
            args = re.sub(r'/I(?=\{)', '/X', args, flags=re.I)  # some entries say "install" to mean "change"
        # ShellExecute, not CreateProcess: uninstallers that need admin rights get the Windows prompt
        os.startfile(exe, 'open', args)
    return True
