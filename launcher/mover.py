"""An installed game's footprint (folder, size, drive) and moving it to another folder or drive.

Stores that track their games (Steam, Epic, GOG, Xbox) have their own Move, which keeps them aware
of the new location: the launcher opens the right place and says which button to press.
Battle.net, EA, Ubisoft and Rockstar games are left to their launchers too: moving the folder behind
their back breaks updates. Games added by hand are moved by the launcher itself: copied with
progress, checked, then the old folder is removed, and the game's paths are updated.
"""
import os
import shutil
import stat
import time

from . import drives, stores

CHUNK = 16 * 1024 * 1024


def folder_size(path):
    """Bytes in a folder and everything under it (links not followed)."""
    total = 0
    stack = [path]
    while stack:
        try:
            with os.scandir(stack.pop()) as it:
                for e in it:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                        elif e.is_file(follow_symlinks=False):
                            total += e.stat(follow_symlinks=False).st_size
                    except OSError:
                        pass
        except OSError:
            pass
    return total


def drive_of(path):
    letter = os.path.splitdrive(os.path.abspath(path or ''))[0][:1].upper()
    return next((d for d in drives.list_drives() if d['letter'] == letter), None)


STORE_MOVES = {
    'steam': 'Steam moves it and keeps track of it. In the game\'s Properties, open Installed Files and choose Move install folder.',
    'epic': 'The Epic Games Launcher moves it and keeps track of it. In your library, choose … on the game, then Manage > Move.',
    'gog': 'GOG Galaxy moves it and keeps track of it. On the game\'s page, open the settings (gear) > Manage installation > Move.',
    'xbox': 'Windows moves it and keeps track of it. In Installed apps, choose … next to the game, then Move.',
}


def plan(game):
    """How a game can be moved: {how: 'store'|'launcher'|'self'|None, label, store}."""
    store = stores.store_of(game)
    folder = game.get('install_dir')
    if store in STORE_MOVES:
        return {'how': 'store', 'store': store, 'label': STORE_MOVES[store]}
    if store in stores.BY_ID:
        name = stores.BY_ID[store]['name']
        return {'how': 'launcher', 'store': store,
                'label': f'{name} keeps track of this game, so moving its folder would break its updates. '
                         f'Use {name}\'s own options to move it (some can only reinstall it on the other drive).'}
    if game['source'] == 'custom' and folder and os.path.isdir(folder) and len(os.path.normpath(folder)) > 3:
        return {'how': 'self', 'store': None,
                'label': 'The launcher copies the game to the folder you pick, checks the copy, then removes the old folder.'}
    return {'how': None, 'store': None, 'label': "The launcher can't tell where this game is installed."}


def store_target(game):
    """What to open for a store's own Move."""
    store = stores.store_of(game)
    if store == 'steam':
        return f'steam://nav/games/details/{game["id"].split(":", 1)[1]}'
    if store == 'gog':
        return f'goggalaxy://openGameView/{game["id"].split(":", 1)[1]}'
    if store == 'xbox':
        return 'ms-settings:appsfeatures'
    return stores.app_path(store)


class MoveError(Exception):
    pass


def check(src, parent):
    """Where the game would go, or MoveError. Returns (dest, bytes needed, same_drive)."""
    src = os.path.normpath(src)
    parent = os.path.normpath(parent)
    dest = os.path.join(parent, os.path.basename(src))
    n = os.path.normcase
    if n(dest) == n(src):
        raise MoveError("That's where it is already.")
    if n(dest).startswith(n(src) + os.sep):
        raise MoveError("It can't be moved into its own folder.")
    if os.path.exists(dest):
        raise MoveError(f'There is already a folder called "{os.path.basename(src)}" there.')
    same = n(os.path.splitdrive(src)[0]) == n(os.path.splitdrive(dest)[0])
    size = folder_size(src)
    if not same and shutil.disk_usage(parent).free < size * 1.02 + 256 * 1024 * 1024:
        raise MoveError('There isn\'t enough free space on that drive.')
    return dest, size, same


def _rm_readonly(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def move(src, dest, size, same_drive, progress=None):
    """Move a game folder. On the same drive it's a rename; otherwise copy (with progress), check, then
    delete the original. A failed copy is removed and the original left as it was."""
    if same_drive:
        os.rename(src, dest)
        return True
    done = 0
    last = 0.0
    try:
        for root, dirs, files in os.walk(src):
            rel = os.path.relpath(root, src)
            target = os.path.normpath(os.path.join(dest, rel))
            os.makedirs(target, exist_ok=True)
            for f in files:
                s, d = os.path.join(root, f), os.path.join(target, f)
                with open(s, 'rb') as fi, open(d, 'wb') as fo:
                    while True:
                        buf = fi.read(CHUNK)
                        if not buf:
                            break
                        fo.write(buf)
                        done += len(buf)
                        if progress and time.time() - last > 0.4:
                            last = time.time()
                            progress(done, size)
                shutil.copystat(s, d)
        if folder_size(dest) != folder_size(src):
            raise MoveError("The copy doesn't match the original.")
    except BaseException:
        shutil.rmtree(dest, onerror=_rm_readonly)
        raise
    if progress:
        progress(size, size)
    try:  # the copy is complete and checked: a file that won't delete only leaves leftovers behind
        shutil.rmtree(src, onerror=_rm_readonly)
    except OSError:
        pass
    return not os.path.exists(src)
