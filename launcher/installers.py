"""Game installers kept in local folders, for games that don't come from a store.

Each folder the user adds is read one level deep:
  - a subfolder is one game (named after the folder); its installer is the best setup file inside it
  - an installer file sitting directly in the folder is one game (named after the file)
Installers are .exe, .msi and .iso files (Windows mounts an .iso when it's opened).
"""
import os
import re

from . import scanners

EXTS = ('.exe', '.msi', '.iso')
MAX_DEPTH = 3
# helpers that ship next to installers but aren't the game's installer
NOT_INSTALLER = re.compile(
    r'vc_?redist|vcredist|directx|dxsetup|dxwebsetup|dotnet|ndp\d|netfx|physx|oalinst|openal|ue4prereq|'
    r'uninst|unins\d|crashreport|updater|patch|readme|autorun|launcher_?helper|easyanticheat|eac_?setup|'
    r'battleye|_commonredist|redist|quicksfv|md5|\bsfv\b|checksum|verify', re.I)
# a download still in progress: its installer isn't usable yet
PARTIAL = ('.part', '.crdownload', '.partial', '.download', '.!qb', '.!ut', '.aria2')
# short forms in download names that store searches don't know
ABBREV = {'FF': 'Final Fantasy', 'GTA': 'Grand Theft Auto', 'RDR': 'Red Dead Redemption', 'MGS': 'Metal Gear Solid'}
ROMAN = ['', 'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII', 'XIII', 'XIV', 'XV', 'XVI']
PREFERRED = re.compile(r'^(setup|install|installer)\b|setup\.exe$|install\.exe$|^setup_', re.I)


def _depth(root, path):
    return os.path.relpath(path, root).count(os.sep)


def _candidates(folder):
    out = []
    for dirpath, dirnames, filenames in os.walk(folder):
        if _depth(folder, dirpath) >= MAX_DEPTH:
            dirnames[:] = []
        dirnames[:] = [d for d in dirnames if not NOT_INSTALLER.search(d)]
        for f in filenames:
            if f.lower().endswith(EXTS) and not NOT_INSTALLER.search(f):
                out.append(os.path.join(dirpath, f))
    return out


def _downloading(folder):
    """True while any file in the folder (or one level down) is an unfinished download."""
    for dirpath, dirnames, filenames in os.walk(folder):
        if any(f.lower().endswith(PARTIAL) for f in filenames):
            return True
        if _depth(folder, dirpath) >= 1:
            dirnames[:] = []
    return False


def _expand(name):
    """'CRISIS CORE: FF7: REUNION' -> 'CRISIS CORE: FINAL FANTASY VII: REUNION'."""
    def sub(m):
        full, num = ABBREV[m.group(1).upper()], m.group(2)
        if num.isdigit() and int(num) < len(ROMAN) and m.group(1).upper() == 'FF':
            num = ROMAN[int(num)]
        full = f'{full} {num}'
        return full.upper() if name.isupper() else full
    return re.sub(r'\b(FF|GTA|RDR|MGS)\s?(\d+|[IVX]+)\b', sub, name, flags=re.I)


def _best(folder):
    """The file most likely to be the game's installer: setup/install named, shallow, then biggest."""
    def score(p):
        name = os.path.basename(p)
        try:
            size = os.path.getsize(p)
        except OSError:
            size = 0
        return (bool(PREFERRED.search(name)), -_depth(folder, p), p.lower().endswith('.msi'), size)
    found = _candidates(folder)
    return max(found, key=score) if found else None


def name_from_file(filename):
    """'setup_the_witcher_3_wild_hunt_4.04_(64bit)_(12345).exe' -> 'The Witcher 3 Wild Hunt'."""
    n = os.path.splitext(filename)[0]
    n = re.sub(r'[\(\[][^\)\]]*[\)\]]', ' ', n)                   # (64bit) [GOG] (12345)
    n = re.sub(r'_+|(?<=\w)-(?=\w)', ' ', n)                      # setup_the_game, Diablo-II-Setup
    n = re.sub(r'^(setup|install|installer)\s+', '', n, flags=re.I)
    n = re.sub(r'\s+(setup|install|installer|win(64|32)?|x64|x86|64bit|32bit)\b.*$', '', n, flags=re.I)
    n = re.sub(r'\s+v?\d+(\.\d+)+.*$', '', n, flags=re.I)        # versions: 4.04, v1.2.3
    n = re.sub(r'\.+', ' ', n)
    n = re.sub(r'\s+', ' ', n).strip(' -')
    if n and (n.islower() or n.isupper()):
        n = n.title()
    return _expand(n)


def name_from_folder(folder):
    n = re.sub(r'[\(\[][^\)\]]*[\)\]]', ' ', os.path.basename(folder.rstrip('\\/')))
    n = re.sub(r'[\s_\-]+v?\d+(\.\d+)+.*$', '', n, flags=re.I)
    n = re.sub(r'[_]+', ' ', n)
    n = re.sub(r'\s*-\s+', ': ', n)
    return _expand(re.sub(r'\s+', ' ', n).strip(' :-'))


def scan(folders):
    """[{name, path, folder}] for every game installer found in the given folders."""
    found, seen = [], set()
    for root in folders:
        try:
            entries = list(os.scandir(root))
        except OSError:
            continue
        for e in entries:
            if e.is_dir():
                if NOT_INSTALLER.search(e.name) or _downloading(e.path):
                    continue
                path, name = _best(e.path), name_from_folder(e.path)
            elif e.is_file() and e.name.lower().endswith(EXTS) and not NOT_INSTALLER.search(e.name):
                path, name = e.path, name_from_file(e.name)
            else:
                continue
            key = scanners.slug(name)
            if not path or not key or key in seen:
                continue
            seen.add(key)
            found.append({'name': name, 'path': path, 'folder': root})
    return found
