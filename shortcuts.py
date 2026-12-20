"""Create Windows shortcuts for PC Console Turbo GT, with its icon.

    python shortcuts.py             shortcut in this folder + Start menu (pin it to the taskbar from there)
    python shortcuts.py --startup   also start the launcher when you sign in
    python shortcuts.py --remove    remove every shortcut this script made
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
NAME = 'PC Console Turbo GT.lnk'
PROGRAMS = os.path.join(os.environ['APPDATA'], r'Microsoft\Windows\Start Menu\Programs')
LINKS = {
    'folder': os.path.join(ROOT, NAME),
    'start menu': os.path.join(PROGRAMS, NAME),
    'startup': os.path.join(PROGRAMS, 'Startup', NAME),
}


def make_link(path):
    pythonw = os.path.join(ROOT, '.venv', 'Scripts', 'pythonw.exe')
    if not os.path.exists(pythonw):
        sys.exit('No .venv found. Run setup.bat first.')
    ps = (
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:LINK);"
        "$s.TargetPath=$env:TARGET;$s.Arguments='\"'+$env:SCRIPT+'\"';"
        "$s.WorkingDirectory=$env:ROOT;$s.IconLocation=$env:ICON+',0';"
        "$s.Description='PC Console Turbo GT';$s.Save()"
    )
    env = dict(os.environ, LINK=path, TARGET=pythonw, SCRIPT=os.path.join(ROOT, 'main.py'),
               ROOT=ROOT, ICON=os.path.join(ROOT, 'assets', 'icon.ico'))
    subprocess.run(['powershell', '-NoProfile', '-Command', ps], check=True, env=env)


def main():
    if '--remove' in sys.argv:
        for where, path in LINKS.items():
            if os.path.exists(path):
                os.remove(path)
                print(f'Removed the {where} shortcut.')
        return
    wanted = ['folder', 'start menu'] + (['startup'] if '--startup' in sys.argv else [])
    for where in wanted:
        make_link(LINKS[where])
        print(f'Created the {where} shortcut: {LINKS[where]}')


if __name__ == '__main__':
    main()
