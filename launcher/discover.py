"""Find games that no store knows about (Battle.net, Rockstar, EA, standalone installs...)
and turn a picked file into a custom-game entry.

A "game folder" is a folder inside one of the usual places games get installed.
For each one, the most likely main executable is chosen by scoring every .exe:
big, shallow, named like the folder = good; uninstallers, redistributables,
crash reporters and editors are ignored.
"""
import math
import os
import re
import subprocess

from .scanners import _drives, read_gdk_config

# Folders (relative to each drive root) where games commonly live.
ROOT_DIRS = [
    'Games', 'Game', 'Blizzard', 'Battle.net Games', 'Rockstar', 'Rockstar Games', 'EA', 'EA Games',
    'Ubisoft', 'Ubisoft Games', 'Amazon Games\\Library', 'Riot Games', 'Origin Games',
    'Program Files\\Rockstar Games', 'Program Files\\EA Games', 'Program Files (x86)\\Origin Games',
    'Program Files (x86)\\Ubisoft\\Ubisoft Game Launcher\\games', 'Program Files\\Epic Games',
]
# Launchers and tools that sit next to games but aren't games.
SKIP_FOLDERS = re.compile(r'^(launcher|social club|ea desktop|battle\.net|\.battle\.net|epic games launcher|'
                          r'ubisoft game launcher|uplay|origin|riot client|common|_commonredist|directx)$', re.I)
JUNK_EXE = re.compile(
    r'unins|uninstall|redist|vcredist|dxsetup|dxweb|directx|crash|reporter|helper|browser|blizzarderror|'
    r'fenris|editor|setup|install|benchmark|ndp\d|quicksfv|vswhere|unitycrash|webhelper|beservice|_be$|'
    r'easyanticheat|eac_|battleye|socialclub|cef|dotnet|^python|^7z|dowser|^ue\d?prereq|touchup|cleanup|'
    r'activation|register|update|patch|server|dedicated|^config|settings|crs-|elevate|vulkan', re.I)
JUNK_DIR = re.compile(r'(^|\\)(_?redist\w*|redistributables|__installer|_installer|directx|support|support64|'
                      r'engine|battleye|easyanticheat|digitalextras|_?commonredist|tools|mods|sdk|'
                      r'prerequisites?|dotnet|vcredist|installers?|crashpad|x86)(\\|$)', re.I)
GENERIC_DIRS = {'bin', 'binaries', 'win64', 'win32', 'x64', 'x86', 'game', 'content', 'wingdk', 'retail',
                'shipping', 'app', 'release', 'build'}
STOP = {'the', 'of', 'and', 'a', 'an', 'edition', 'game', 'games'}
MAX_DEPTH = 4


def _norm(s):
    return re.sub(r'[^a-z0-9]', '', s.lower())


def _tokens(name):
    return [t for t in re.findall(r'[a-z0-9]+', name.lower()) if len(t) > 1 and t not in STOP]


def clean_name(folder_name):
    """'Halo - Campaign Evolved' -> 'Halo: Campaign Evolved' (stores swap colons for dashes in paths)."""
    name = re.sub(r'\s*-\s+', ': ', folder_name.strip())
    return re.sub(r'\s+', ' ', name).strip(' :')


def _exes(folder, max_depth=MAX_DEPTH):
    out = []
    for dirpath, dirnames, filenames in os.walk(folder):
        rel_dir = os.path.relpath(dirpath, folder)
        depth = 0 if rel_dir == '.' else rel_dir.count(os.sep) + 1
        if depth >= max_depth:
            dirnames[:] = []
        if rel_dir != '.' and JUNK_DIR.search(rel_dir):
            dirnames[:] = []
            continue
        for f in filenames:
            if f.lower().endswith('.exe') and not JUNK_EXE.search(os.path.splitext(f)[0]):
                p = os.path.join(dirpath, f)
                try:
                    out.append((p, os.path.getsize(p), depth))
                except OSError:
                    pass
    return out


def _score(path, size, depth, folder_name):
    stem = os.path.splitext(os.path.basename(path))[0]
    ns = _norm(stem)
    toks = _tokens(folder_name)
    sim = sum(1 for t in toks if t in ns) / len(toks) if toks else 0
    initials = ''.join(t[0] for t in toks)
    if len(initials) >= 2 and ns.startswith(initials):
        sim = max(sim, 0.8)
    s = sim * 10 + math.log10(max(size, 1)) * 2 - depth
    if 'launcher' in ns:
        s -= 3
    if ns.startswith('play'):
        s += 8  # e.g. PlayGTAV.exe: the publisher's intended entry point
    if 'shipping' in ns:
        s += 2
    return s - len(stem) * 0.05  # tie-break: TS4_x64 over TS4_x64_fpb


def best_exe(folder, name=None):
    exes = _exes(folder)
    if not exes:
        return None
    name = name or os.path.basename(folder)
    return max(exes, key=lambda e: _score(e[0], e[1], e[2], name))[0]


def _bundle(folder):
    """Folders like 'Final Fantasy I-VI Bundle' that hold one game per subfolder."""
    if any(d == 0 for _, _, d in _exes(folder, max_depth=1)):
        return None
    games = []
    for sub in sorted(os.listdir(folder)):
        p = os.path.join(folder, sub)
        if not os.path.isdir(p) or JUNK_DIR.search(sub):
            continue
        top = [e for e in _exes(p, max_depth=1) if e[2] == 0]
        if top:
            exe = max(top, key=lambda e: _score(e[0], e[1], 0, sub))[0]
            games.append((os.path.splitext(os.path.basename(exe))[0], exe, p))
    return games if len(games) >= 2 else None


def _candidate(name, exe, folder):
    return {'name': name, 'exe': exe, 'install_dir': folder,
            'rel': os.path.relpath(exe, os.path.dirname(folder))}


def scan_folder(folder):
    """Candidates inside one folder: the folder itself if it is a game, else each subfolder."""
    if not os.path.isdir(folder):
        return []
    if os.path.exists(os.path.join(folder, 'Content', 'MicrosoftGame.config')):
        return []  # Xbox app game: picked up automatically
    if any(d == 0 for _, _, d in _exes(folder, max_depth=1)):
        exe = best_exe(folder)
        return [_candidate(clean_name(os.path.basename(folder)), exe, folder)] if exe else []
    found = []
    for entry in sorted(os.listdir(folder)):
        path = os.path.join(folder, entry)
        if not os.path.isdir(path) or SKIP_FOLDERS.match(entry) or entry.startswith(('.', '$')):
            continue
        if os.path.exists(os.path.join(path, 'Content', 'MicrosoftGame.config')):
            continue
        bundle = _bundle(path)
        if bundle:
            found += [_candidate(n, exe, p) for n, exe, p in bundle]
            continue
        exe = best_exe(path, entry)
        if exe:
            found.append(_candidate(clean_name(entry), exe, path))
    return found


def scan_pc():
    roots = []
    for drive in _drives():
        for rel in ROOT_DIRS:
            p = os.path.join(drive, rel)
            if os.path.isdir(p):
                roots.append(p)
    found = []
    for root in roots:
        try:
            found += scan_folder(root)
        except OSError:
            pass
    return found


# ------------------------------------------------------------ picking a single file
def _shortcut_target(lnk):
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK);"
          "Write-Output $s.TargetPath; Write-Output $s.Arguments; Write-Output $s.WorkingDirectory")
    try:
        out = subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, text=True,
                             env=dict(os.environ, LNK=lnk), timeout=10,
                             creationflags=subprocess.CREATE_NO_WINDOW).stdout.splitlines()
    except (OSError, subprocess.TimeoutExpired):
        return None, '', ''
    out += ['', '', '']
    return out[0].strip() or None, out[1].strip(), out[2].strip()


CONTAINERS = ({_norm(os.path.basename(r)) for r in ROOT_DIRS} | {'programfiles', 'programfilesx86', 'steamapps',
                                                                 'common', 'xboxgames', 'gog', 'epic'}) - GENERIC_DIRS


def _name_from_path(exe):
    """Pick the folder that names the game: e.g. for
    D:\\Games\\Halo - Campaign Evolved\\Meteorite\\Binaries\\Win64\\HaloCampaignEvolved.exe
    that is 'Halo - Campaign Evolved', not the engine project folder 'Meteorite'."""
    stem = _norm(os.path.splitext(os.path.basename(exe))[0])
    ancestors, d = [], os.path.dirname(exe)
    while True:
        parent = os.path.dirname(d)
        base = os.path.basename(d)
        if parent == d or _norm(base) in CONTAINERS:
            break
        if base.lower() not in GENERIC_DIRS:
            ancestors.append(d)
        d = parent
    if not ancestors:
        return clean_name(os.path.splitext(os.path.basename(exe))[0]), os.path.dirname(exe)

    def sim(folder):
        toks = _tokens(os.path.basename(folder))
        if not toks:
            return 0
        s = sum(1 for t in toks if t in stem) / len(toks)
        initials = ''.join(t[0] for t in toks)
        return max(s, 0.8) if len(initials) >= 2 and stem.startswith(initials) else s

    best = max(ancestors, key=sim)
    if sim(best) == 0:
        best = ancestors[-1]  # nothing matches: the outermost folder is usually the game's
    return clean_name(os.path.basename(best)), best


def describe_file(path):
    """Turn a picked .exe/.lnk/.url/.bat into a custom-game entry (not yet saved)."""
    ext = os.path.splitext(path)[1].lower()
    if ext == '.url':
        url = ''
        with open(path, encoding='utf-8', errors='ignore') as f:
            for line in f:
                if line.lower().startswith('url='):
                    url = line[4:].strip()
        return {'name': clean_name(os.path.splitext(os.path.basename(path))[0]), 'uri': url} if url else None
    if ext == '.lnk':
        target, args, cwd = _shortcut_target(path)
        name = clean_name(os.path.splitext(os.path.basename(path))[0])
        if target and target.lower().endswith('.exe') and os.path.exists(target):
            entry = {'name': name, 'exe': target, 'install_dir': os.path.dirname(target)}
            if args:
                entry['args'] = args
            if cwd:
                entry['cwd'] = cwd
            return entry
        return {'name': name, 'uri': path}  # store/app shortcuts: let Windows open them
    name, folder = _name_from_path(path)
    return {'name': name, 'exe': path, 'install_dir': folder}
