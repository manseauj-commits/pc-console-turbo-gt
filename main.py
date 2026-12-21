"""PC Console Turbo GT: a full-screen, controller-driven front end for PC games."""
import json
import logging
import logging.handlers
import os
import shutil
import sys
import threading
import time

import webview

from launcher import artwork, discover, elevate, installers, metadata, monitors, owned, scanners, stores, uninstall, winsys

ROOT = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(ROOT, 'config.json')
STATE = os.path.join(ROOT, 'data', 'state.json')
TITLE = 'PC Console Turbo GT'
ICON = os.path.join(ROOT, 'assets', 'icon.ico')

DEFAULT_CONFIG = {
    'custom_games': [],
    'hidden': [],
}


def _read_json(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except ValueError as e:
        print(f'[config] could not parse {path}: {e}')
        return default


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


class Api:
    def __init__(self):
        self._window = None
        self._lock = threading.Lock()
        self._games = {}
        self._art_thread = None
        existed = os.path.exists(STATE)
        self._state = _read_json(STATE, {'games': {}, 'settings': {'sounds': True}})
        if existed:  # people who used the launcher before the welcome screen existed don't need it
            self._state.setdefault('settings', {}).setdefault('welcomed', True)
        self._all_games = []
        if not os.path.exists(CONFIG):
            _write_json(CONFIG, DEFAULT_CONFIG)

    # ------------------------------------------------------------ helpers
    def _save(self):
        with self._lock:
            _write_json(STATE, self._state)

    def _gstate(self, gid):
        return self._state['games'].setdefault(gid, {})

    def _public(self, g, meta=None):
        s = self._state['games'].get(g['id'], {})
        return {
            'id': g['id'],
            'name': g['name'],
            'source': g['source'],
            'art': artwork.urls_for(g),
            'meta': meta if meta is not None else (metadata.get(g['id']) or {}),
            'last_played': s.get('last_played', 0),
            'playtime': s.get('playtime', 0),
            'favorite': s.get('favorite', False),
            'difficulty': s.get('difficulty'),
            'can_elevate': elevate.supported(g.get('launch')),
            'elevated': bool(s.get('elevated')),
        }

    def _emit(self, event, payload):
        if self._window:
            self._window.evaluate_js(f'window.launcherEvent && window.launcherEvent({json.dumps(event)}, {json.dumps(payload)})')

    def _start_art(self, force=False):
        if self._art_thread and self._art_thread.is_alive():
            return
        games = list(self._games.values())

        def run():
            artwork.fetch_all(games, lambda gid, urls: self._emit('art', {'id': gid, 'art': urls}), force)
            metadata.fetch_all(games, lambda gid, data: self._emit('meta', {'id': gid, 'meta': data}), force)
            self._emit('art-done', {})

        self._art_thread = threading.Thread(target=run, daemon=True)
        self._art_thread.start()

    # ------------------------------------------------------------ JS API
    def get_library(self, rescan=False):
        config = _read_json(CONFIG, DEFAULT_CONFIG)
        hidden = set(config.get('hidden', [])) | {
            gid for gid, s in self._state['games'].items() if s.get('hidden')}
        self._all_games = scanners.scan_all(config)
        off = self._stores_off()
        games = [g for g in self._all_games if g['id'] not in hidden and stores.store_of(g) not in off]
        self._games = {g['id']: g for g in games}
        self._start_art(force=rescan)
        meta = metadata.all_cached()
        return {
            'games': [self._public(g, meta.get(g['id'], {})) for g in games],
            'settings': self._state.get('settings', {}),
        }

    def launch(self, gid):
        g = self._games.get(gid)
        if not g:
            return {'ok': False, 'error': 'Game not found'}
        launched_at = time.time()
        logging.getLogger('launcher.session').info('launching %s (%s)', g['name'], g['launch'].get('target'))
        try:
            if self._gstate(gid).get('elevated') and elevate.exists(gid):
                elevate.run(gid)  # starts as admin with no prompt (see launcher/elevate.py)
            else:
                winsys.launch(g['launch'])
        except Exception as e:
            return {'ok': False, 'error': str(e)}
        self._gstate(gid)['last_played'] = time.time()
        self._save()

        def started():
            self._emit('game-started', {'id': gid})

        def step_aside():
            # Full screen, the launcher would stay on top of the game: get out of its way.
            if self._window:
                self._window.minimize()

        def exited(seconds):
            st = self._gstate(gid)
            st['playtime'] = st.get('playtime', 0) + max(seconds, 0)
            st['last_played'] = time.time()
            self._save()
            if self._window:
                self._window.restore()
            winsys.bring_to_front(TITLE)
            self._emit('game-exited', {'id': gid, 'game': self._public(g)})

        winsys.GameSession(g.get('install_dir'), started, exited, step_aside, launched_at)
        return {'ok': True}

    def set_elevated(self, gid, value):
        """Turn "Always allow admin rights" on or off. Windows asks once either way."""
        g = self._games.get(gid)
        if not g or not elevate.supported(g.get('launch')):
            return {'ok': False, 'error': 'Only games started from their own .exe can do this'}
        try:
            if value:
                elevate.create(gid, g['launch'])
            else:
                elevate.remove(gid)
        except Exception as e:
            return {'ok': False, 'error': str(e)}
        st = self._gstate(gid)
        if value:
            st['elevated'] = True
        else:
            st.pop('elevated', None)
        self._save()
        return {'ok': True}

    def set_favorite(self, gid, value):
        self._gstate(gid)['favorite'] = bool(value)
        self._save()
        return True

    def set_difficulty(self, gid, value):
        if value in ('easy', 'normal', 'hard', 'brutal'):
            self._gstate(gid)['difficulty'] = value
        else:
            self._gstate(gid).pop('difficulty', None)
        self._save()
        return True

    def hide_game(self, gid):
        self._gstate(gid)['hidden'] = True
        self._save()
        return True

    def unhide_all(self):
        for s in self._state['games'].values():
            s.pop('hidden', None)
        self._save()
        return True

    # ------------------------------------------------------------ stores
    def _stores_off(self):
        return set(self._state.get('settings', {}).get('stores_off', []))

    def get_stores(self):
        if not self._all_games:
            self.get_library()
        return stores.status(self._all_games, self._stores_off())

    def set_store(self, store_id, on):
        """Show or hide a store's games everywhere in the launcher. Nothing is uninstalled."""
        off = self._stores_off()
        off.discard(store_id) if on else off.add(store_id)
        self._state.setdefault('settings', {})['stores_off'] = sorted(off)
        self._save()
        return True

    def open_store(self, store_id):
        """Open a store's own app, and step aside so it shows."""
        try:
            ok = stores.open_app(store_id)
        except OSError as e:
            logging.getLogger('launcher').warning('open store %s: %s', store_id, e)
            return False
        if ok and self._window:
            threading.Timer(1.5, self._window.minimize).start()
        return ok

    def set_setting(self, key, value):
        self._state.setdefault('settings', {})[key] = value
        self._save()
        return True

    # ------------------------------------------------------------ adding games
    def _not_in_library(self, candidates):
        norm = lambda p: os.path.normcase(os.path.normpath(p)) if p else None
        known_dirs = {norm(g.get('install_dir')) for g in self._games.values() if g.get('install_dir')}
        known_names = {scanners.slug(g['name']) for g in self._games.values()}
        config = _read_json(CONFIG, DEFAULT_CONFIG)
        known_names |= {scanners.slug(g.get('name', '')) for g in config.get('custom_games', [])}

        def known(c):
            d = norm(c.get('install_dir'))
            if scanners.slug(c['name']) in known_names:
                return True
            return d and any(d == k or d.startswith(k + os.sep) or k.startswith(d + os.sep) for k in known_dirs)

        return [c for c in candidates if not known(c)]

    def find_games(self):
        """Scan the usual install folders for games no store reported."""
        return self._not_in_library(discover.scan_pc())

    def scan_folder(self):
        """Let the user pick a folder, then look for games inside it."""
        picked = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        if not picked:
            return None
        return self._not_in_library(discover.scan_folder(picked[0] if isinstance(picked, (list, tuple)) else picked))

    def browse_game(self):
        """Let the user pick a program or shortcut; returns a draft entry to confirm."""
        picked = self._window.create_file_dialog(
            webview.FileDialog.OPEN,
            file_types=('Games and shortcuts (*.exe;*.lnk;*.url;*.bat;*.cmd)', 'All files (*.*)'))
        if not picked:
            return None
        return discover.describe_file(picked[0] if isinstance(picked, (list, tuple)) else picked)

    def add_games(self, entries):
        config = _read_json(CONFIG, DEFAULT_CONFIG)
        games = config.setdefault('custom_games', [])
        have = {scanners.slug(g.get('name', '')) for g in games}
        added = 0
        for e in entries:
            name = (e.get('name') or '').strip()
            if not name or scanners.slug(name) in have or not (e.get('exe') or e.get('uri')):
                continue
            entry = {'name': name}
            for k in ('exe', 'args', 'cwd', 'uri', 'install_dir'):
                if e.get(k):
                    entry[k] = e[k]
            games.append(entry)
            have.add(scanners.slug(name))
            added += 1
        _write_json(CONFIG, config)
        return added

    def remove_custom(self, gid):
        config = _read_json(CONFIG, DEFAULT_CONFIG)
        before = len(config.get('custom_games', []))
        config['custom_games'] = [g for g in config.get('custom_games', [])
                                  if f'custom:{scanners.slug(g.get("name", ""))}' != gid]
        _write_json(CONFIG, config)
        if self._state['games'].get(gid, {}).pop('elevated', None):
            elevate.forget(gid)
            self._save()
        return len(config['custom_games']) < before

    # ------------------------------------------------------------ owned but not installed
    def get_owned(self):
        """Games owned in Steam, Epic or GOG that aren't installed. Slow (a few seconds) only the first time."""
        if not self._all_games:
            self.get_library()
        try:
            found = owned.scan(self._all_games, self._stores_off(), self._installer_folders())
            self._local_installers = {st['install'] for m in found for st in m['stores'] if st['source'] == 'local'}
        except Exception as e:
            logging.getLogger('launcher').exception('owned games scan failed')
            return {'ok': False, 'error': str(e), 'games': []}
        meta = metadata.all_cached()
        self._fetch_owned_meta(found)
        return {'ok': True, 'games': [{**{k: v for k, v in m.items() if k != 'art_hint'}, 'meta': meta.get(m['id'])}
                                      for m in found]}

    def _fetch_owned_meta(self, found):
        """Descriptions, scores and features for the owned list, filled in row by row as they arrive.
        Slower pacing than the library: there can be hundreds, and Steam rate-limits its store API."""
        if getattr(self, '_owned_thread', None) and self._owned_thread.is_alive():
            return
        todo = [m for m in found if m['art_hint'] or any(st['source'] == 'local' for st in m['stores'])]

        def run():
            metadata.fetch_all(todo, lambda gid, data: self._emit('owned-meta', {'id': gid, 'meta': data}), pace=1.0)

        self._owned_thread = threading.Thread(target=run, daemon=True)
        self._owned_thread.start()

    def install_owned(self, uri):
        """Open the store's install page for a game (or run a local installer), and step aside so it shows."""
        stores = uri.startswith(('steam://install/', 'com.epicgames.launcher://apps/', 'goggalaxy://openGameView/'))
        local = uri in getattr(self, '_local_installers', set())  # only installers the last scan found
        if not (stores or local):
            return False
        try:
            os.startfile(uri)
        except OSError as e:
            logging.getLogger('launcher').warning('install %s: %s', uri, e)
            return False
        if self._window:
            threading.Timer(1.5, self._window.minimize).start()
        return True

    # ------------------------------------------------------------ uninstalling
    def _find(self, gid):
        return next((g for g in self._all_games if g['id'] == gid), None) or self._games.get(gid)

    def uninstall_info(self, gid):
        """How a game would be uninstalled, to show before asking: {how, label}, or None."""
        g = self._find(gid)
        return uninstall.plan(g) if g else None

    def uninstall_game(self, gid):
        """Start uninstalling a game. The store or the uninstaller asks the user to confirm."""
        g = self._find(gid)
        try:
            ok = bool(g) and uninstall.run(g)
        except OSError as e:
            logging.getLogger('launcher').warning('uninstall %s: %s', gid, e)
            return False
        if ok and self._window:
            threading.Timer(1.5, self._window.minimize).start()
        return ok

    def open_settings_apps(self):
        """Windows Settings at Installed apps, for games the launcher can't uninstall itself."""
        os.startfile('ms-settings:appsfeatures')
        if self._window:
            threading.Timer(1.5, self._window.minimize).start()
        return True

    def is_installed(self, gid):
        """Whether a game's folder is still there (for games no store tracks)."""
        g = self._find(gid)
        return bool(g and g.get('install_dir') and os.path.isdir(g['install_dir']))

    # ------------------------------------------------------------ installer folders
    def _installer_folders(self):
        return [f for f in self._state.get('settings', {}).get('installer_folders', []) if os.path.isdir(f)]

    def get_installer_folders(self):
        """The folders searched for game installers, each with how many it holds."""
        out = []
        for f in self._state.get('settings', {}).get('installer_folders', []):
            ok = os.path.isdir(f)
            out.append({'path': f, 'found': ok, 'count': len(installers.scan([f])) if ok else 0})
        return out

    def add_installer_folder(self):
        """Pick a folder of game installers. Returns its entry, or None if the dialog was cancelled."""
        picked = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        if not picked:
            return None
        path = os.path.normpath(picked[0] if isinstance(picked, (list, tuple)) else picked)
        folders = self._state.setdefault('settings', {}).setdefault('installer_folders', [])
        if os.path.normcase(path) not in {os.path.normcase(f) for f in folders}:
            folders.append(path)
            self._save()
        return {'path': path, 'found': True, 'count': len(installers.scan([path]))}

    def remove_installer_folder(self, path):
        settings = self._state.setdefault('settings', {})
        settings['installer_folders'] = [f for f in settings.get('installer_folders', []) if f != path]
        self._save()
        return True

    def list_displays(self):
        current = monitors.device_of_window(TITLE)
        return [dict(m, current=m['device'] == current) for m in monitors.list_monitors()]

    def move_to_display(self, device):
        m = next((m for m in monitors.list_monitors() if m['device'] == device), None)
        if not m or not self._window:
            return False
        w = self._window
        if self._fullscreen:
            w.toggle_fullscreen()  # leave fullscreen so the window can be moved
            time.sleep(0.15)
        w.move(m['x'] + 40, m['y'] + 40)
        time.sleep(0.15)
        if self._fullscreen:
            w.toggle_fullscreen()  # fullscreen again, now on the new monitor
        self._state.setdefault('settings', {})['display'] = {'device': m['device'], 'name': m['name']}
        self._save()
        return True

    def power(self, action):
        if action == 'exit':
            threading.Timer(0.2, self._window.destroy).start()
        elif action in ('sleep', 'restart', 'shutdown'):
            winsys.power(action)
        return True


def _saved_screen(saved):
    """The pywebview screen for the display chosen last time (matched by device, then by name)."""
    if not saved:
        return None
    mons = monitors.list_monitors()
    m = next((m for m in mons if m['device'] == saved.get('device')), None) \
        or next((m for m in mons if m['name'] == saved.get('name')), None)
    if not m:
        return None  # that display is off or unplugged: use the default
    return next((s for s in webview.screens if s.x == m['x'] and s.y == m['y']), None)


def main():
    # UI sounds should play from controller input, which browsers don't count as a "user gesture".
    os.environ.setdefault('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS', '--autoplay-policy=no-user-gesture-required')
    os.makedirs(os.path.join(ROOT, 'data'), exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(os.path.join(ROOT, 'data', 'launcher.log'),
                                                   maxBytes=256 * 1024, backupCount=1, encoding='utf-8')
    logging.basicConfig(level=logging.INFO, handlers=[handler], format='%(asctime)s %(name)s: %(message)s')
    winsys.set_app_id('JeffManseau.PCConsoleTurboGT')
    api = Api()
    debug = '--debug' in sys.argv
    windowed = '--windowed' in sys.argv
    api._fullscreen = not windowed
    window = webview.create_window(
        TITLE,
        url=os.path.join(ROOT, 'ui', 'index.html'),
        js_api=api,
        fullscreen=not windowed,
        width=1600, height=900,
        background_color='#05070c',
        screen=_saved_screen(api._state.get('settings', {}).get('display')),
    )
    api._window = window
    window.events.shown += lambda: winsys.set_window_icon(TITLE, ICON)
    # WebView2 caches the UI's own files on disk; after an update it could keep serving old
    # CSS/JS. They load from this folder in milliseconds, so start every session without that cache.
    for cache in ('Cache', 'Code Cache'):
        shutil.rmtree(os.path.join(ROOT, 'data', 'webview', 'EBWebView', 'Default', cache), ignore_errors=True)
    webview.start(debug=debug, http_server=True, private_mode=False,
                  storage_path=os.path.join(ROOT, 'data', 'webview'))


if __name__ == '__main__':
    main()
