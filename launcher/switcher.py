"""Setup Switcher (a separate tool, normally in a folder next to this one): its display and audio
profiles, such as TV and NoTV, so the launcher can offer the TV setup when it opens and the desk
setup when exiting to the desktop.

The launcher runs the tool's cli.py with the Python the tool itself runs on (it needs pywin32 and
pycaw, which the launcher doesn't), and reads one line of JSON back.
"""
import json
import os
import re
import shutil
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NO_WINDOW = subprocess.CREATE_NO_WINDOW


def find_dir(saved=None):
    for d in (saved, os.path.join(os.path.dirname(ROOT), 'setup-switcher')):
        if d and os.path.isfile(os.path.join(d, 'cli.py')) and os.path.isfile(os.path.join(d, 'profiles.py')):
            return d
    return None


def _python(console=True):
    """The Python the tool runs on: the one on PATH (as its run.bat uses), not this app's venv."""
    for name in (('python', 'py') if console else ('pythonw', 'pyw', 'python')):
        p = shutil.which(name)
        if p and '.venv' not in p.lower():
            return p
    return None


def _run(folder, args, timeout):
    py = _python()
    if not py:
        raise RuntimeError("Python wasn't found on this PC")
    r = subprocess.run([py, os.path.join(folder, 'cli.py'), *args], cwd=folder, capture_output=True,
                       text=True, timeout=timeout, creationflags=NO_WINDOW)
    line = (r.stdout or '').strip().splitlines()[-1:] or ['']
    try:
        return json.loads(line[0])
    except ValueError:
        raise RuntimeError((r.stderr or r.stdout or 'Setup Switcher gave no answer').strip().splitlines()[-1])


def status(folder):
    """{'profiles': [...], 'current': name or None}."""
    return _run(folder, ['status'], 20)


def apply(folder, name):
    """Switch now and wait for it: {'ok': bool, 'warnings': [...]}. Takes a few seconds, more if the
    graphics driver has to be reset."""
    return _run(folder, ['apply', name], 90)


def apply_detached(folder, name):
    """Start a switch and don't wait (used when the launcher is closing)."""
    py = _python(console=False) or _python()
    subprocess.Popen([py, os.path.join(folder, 'cli.py'), 'apply', name], cwd=folder,
                     creationflags=NO_WINDOW | subprocess.DETACHED_PROCESS)


def guess_profiles(names):
    """(TV profile, desk profile) from the profile names: 'TV' and 'NoTV' style names."""
    tv = next((n for n in names if re.fullmatch(r'\s*tv\s*', n, re.I)), None) \
        or next((n for n in names if re.search(r'tv|living|couch|console', n, re.I) and not re.search(r'no\s*-?tv', n, re.I)), None)
    desk = next((n for n in names if re.search(r'no\s*-?tv|desk|office|work|pc', n, re.I) and n != tv), None) \
        or next((n for n in names if n != tv), None)
    return tv, desk
