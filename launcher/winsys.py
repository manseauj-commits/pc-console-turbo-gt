"""Windows helpers: process watching, bringing the launcher forward, power actions."""
import ctypes
import logging
import os
import subprocess
import threading
import time
from ctypes import wintypes

psapi = ctypes.WinDLL('psapi')
kernel32 = ctypes.WinDLL('kernel32')
user32 = ctypes.WinDLL('user32')

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
log = logging.getLogger('launcher.session')
kernel32.OpenProcess.restype = wintypes.HANDLE
user32.FindWindowW.restype = wintypes.HWND


def process_paths():
    """Full executable paths of every process we're allowed to inspect."""
    arr = (wintypes.DWORD * 4096)()
    needed = wintypes.DWORD()
    if not psapi.EnumProcesses(arr, ctypes.sizeof(arr), ctypes.byref(needed)):
        return []
    paths = []
    buf = ctypes.create_unicode_buffer(1024)
    for pid in arr[:needed.value // ctypes.sizeof(wintypes.DWORD)]:
        h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            continue
        size = wintypes.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            paths.append(buf.value)
        kernel32.CloseHandle(h)
    return paths


def _running_in(folder):
    folder = os.path.normcase(os.path.normpath(folder)) + os.sep
    return any(os.path.normcase(p).startswith(folder) for p in process_paths())


# ------------------------------------------------------------------ game sessions
# Store launchers and their helpers. Their windows count as "the game" only until a real
# game window shows up, so the launcher steps aside for a Battle.net login or a Steam
# update dialog, but doesn't wait for Steam itself to close before coming back.
LAUNCHER_EXES = {
    'steam.exe', 'steamwebhelper.exe', 'epicgameslauncher.exe', 'epicwebhelper.exe',
    'battle.net.exe', 'battle.net launcher.exe', 'agent.exe', 'eadesktop.exe', 'eabackgroundservice.exe',
    'galaxyclient.exe', 'galaxyclient helper.exe', 'upc.exe', 'ubisoftconnect.exe', 'ubisoftgamelauncher.exe',
    'rockstarservice.exe', 'launcher.exe', 'launcherpatcher.exe', 'socialclubhelper.exe',
    'xboxpcapp.exe', 'gamingservices.exe', 'gamebarpresencewriter.exe', 'applicationframehost.exe',
    'explorer.exe', 'searchhost.exe', 'shellexperiencehost.exe', 'startmenuexperiencehost.exe',
    'textinputhost.exe', 'msedgewebview2.exe', 'crashreportclient.exe',
}

kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindow.restype = wintypes.HWND
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
_EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def _process_info(pid):
    """(exe path, creation time as a Unix timestamp) or None."""
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return None
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buf))
        path = buf.value if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)) else ''
        times = [wintypes.FILETIME() for _ in range(4)]
        if not kernel32.GetProcessTimes(h, *[ctypes.byref(t) for t in times]):
            return None
        ft = (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
        return path, ft / 1e7 - 11644473600  # FILETIME (100ns since 1601) to Unix time
    finally:
        kernel32.CloseHandle(h)


# Store apps whose window pops up while they start a game: kept minimised behind the launch screen
# for a while (see GameSession), since they start the game on their own.
STORE_WINDOW_EXES = {'battle.net.exe', 'eadesktop.exe', 'upc.exe', 'ubisoftconnect.exe',
                     'launcherpatcher.exe', 'socialclubhelper.exe'}


def _is_store_window_exe(path):
    name = os.path.basename(path).lower()
    if name in STORE_WINDOW_EXES:
        return True
    return name == 'launcher.exe' and 'rockstar games' in path.lower()  # Rockstar's is plainly named


def store_windows():
    """Visible, not minimised windows of store apps: [(hwnd, exe name)]."""
    out = []
    for hwnd, pid in _app_windows():
        if user32.IsIconic(hwnd):
            continue
        info = _process_info(pid)
        if info and _is_store_window_exe(info[0]):
            out.append((hwnd, os.path.basename(info[0])))
    return out


def _app_windows():
    """Visible, reasonably large (or minimised) top-level windows: [(hwnd, pid)]."""
    found = []
    own = os.getpid()

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):  # GW_OWNER: owned popups aren't main windows
            return True
        if user32.GetWindowLongW(hwnd, -20) & 0x80:  # WS_EX_TOOLWINDOW
            return True
        cloaked = ctypes.c_int(0)
        ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)  # DWMWA_CLOAKED
        if cloaked.value:
            return True
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        if (r.right - r.left < 320 or r.bottom - r.top < 200) and not user32.IsIconic(hwnd):
            return True  # minimised windows shrink to a stub, but they still count
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value != own:
            found.append((hwnd, pid.value))
        return True

    user32.EnumWindows(_EnumProc(cb), 0)
    return found


def _focus(hwnd):
    user32.keybd_event(0x12, 0, 0, 0)  # Alt tap: lets us hand the foreground to another process
    user32.keybd_event(0x12, 0, 2, 0)
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    user32.SetForegroundWindow(hwnd)


class GameSession:
    """Follows one launched game: steps the launcher aside when the game's window appears,
    and calls it back once every window the game opened has closed.

    "The game" is any process that opens a window after the launch (or runs from the
    game's install folder), so this works for Steam, Store, Battle.net and shortcut games
    alike, and survives a launcher handing off to the real game exe.
    """
    current = None

    def __init__(self, install_dir, on_started, on_exited, step_aside, launched_at=None, start_timeout=300, on_status=None,
                 hide_stores=0, on_hid=None):
        if GameSession.current:
            GameSession.current.cancel()
        GameSession.current = self
        self.t0 = (launched_at or time.time()) - 1
        self.install_dir = install_dir if install_dir and os.path.isdir(install_dir) and len(os.path.normpath(install_dir)) >= 6 else None
        self.on_started, self.on_exited, self.step_aside = on_started, on_exited, step_aside
        self.on_status = on_status or (lambda state: None)  # 'window' / 'process' / 'gone' / 'store', as it changes
        # For this many seconds, store app windows that pop up while the game starts are minimised;
        # after that they're shown again, as one may be waiting for the user (a sign-in, an update).
        self.hide_stores, self.on_hid, self.hidden = hide_stores, on_hid or (lambda: None), []
        self.start_timeout = start_timeout
        self.cancelled = False
        self.procs = {}  # pid -> (creation time, is_launcher)
        self.adopt_until = None  # stop adopting new processes a while after the game shows up
        threading.Thread(target=self._run, daemon=True).start()

    def cancel(self):
        self.cancelled = True

    def _ours(self, pid, info):
        path, created = info
        if self.install_dir and os.path.normcase(path).startswith(os.path.normcase(os.path.normpath(self.install_dir)) + os.sep):
            return True
        return created >= self.t0 and (self.adopt_until is None or created <= self.adopt_until)

    def _scan(self):
        """Track game windows; returns the best window to focus (a real game's, if any)."""
        best = None
        for hwnd, pid in _app_windows():
            info = self.procs.get(pid)
            fresh = _process_info(pid)
            if not fresh:
                continue
            if info and abs(info[0] - fresh[1]) > 1:  # pid was reused by a new process
                info = None
            if not info:
                if not self._ours(pid, fresh):
                    continue
                info = (fresh[1], os.path.basename(fresh[0]).lower() in LAUNCHER_EXES)
                self.procs[pid] = info
                if not info[1] and self.adopt_until is None:
                    self.adopt_until = time.time() + 90  # time enough for a hand-off to the real game exe
            if best is None or (best[1] and not info[1]):
                best = (hwnd, info[1])
        return best

    def _status(self):
        """'window' while the game has a window, 'process' if only windowless processes linger, else 'gone'."""
        game_seen = any(not launcher for _, launcher in self.procs.values())
        counts = lambda launcher: not (launcher and game_seen)  # launchers count until the real game shows up
        with_window = {pid for _, pid in _app_windows()}
        lingering = False
        for pid, (created, launcher) in list(self.procs.items()):
            info = _process_info(pid)
            if not info or abs(info[1] - created) > 1:
                del self.procs[pid]
                continue
            if counts(launcher):
                if pid in with_window:
                    return 'window'
                lingering = True
        if self.install_dir and _running_in(self.install_dir):
            lingering = True
        return 'process' if lingering else 'gone'

    def _hide_store_windows(self):
        found = store_windows()
        for hwnd, name in found:
            user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE: the window under it (the launch screen) takes over
            if hwnd not in [h for h, _ in self.hidden]:
                self.hidden.append((hwnd, name))
                log.info('kept %s minimised while the game starts', name)
        if found:
            self.on_hid()

    def _show_store_windows(self):
        """No game yet: the store may be waiting for the user, so bring back what was minimised."""
        log.info('no game window yet; showing %s again', ', '.join(n for _, n in self.hidden))
        shown = [h for h, _ in self.hidden if user32.IsWindow(h)]
        self.hidden = []
        for h in shown:
            user32.ShowWindow(h, 9)
        if shown:
            _focus(shown[-1])
            self.on_status('store')

    def _run(self):
        try:
            self._follow()
        except Exception:
            log.exception('game session failed')
        finally:
            if GameSession.current is self:
                GameSession.current = None

    def _follow(self):
        deadline = time.time() + self.start_timeout
        hide_until = time.time() + self.hide_stores
        best = None
        while not self.cancelled and not best:
            best = self._scan()
            hiding = time.time() < hide_until
            if hiding:
                self._hide_store_windows()
                if best and best[1]:
                    best = None  # only a store app's window so far: keep waiting for the game's
            elif self.hidden:
                self._show_store_windows()
            if not best:
                if time.time() > deadline:
                    log.info('no game window appeared within %ss; giving up', self.start_timeout)
                    return
                time.sleep(0.5 if hiding else 1)
        if self.cancelled:
            return
        started = last_window = time.time()
        log.info('game window up after %.1fs; tracking %s', started - self.t0, self._describe())
        self.step_aside(best[0])
        time.sleep(0.4)
        _focus(best[0])
        self.on_started()
        gone_for = windowless_for = 0
        # Back to the launcher after ~6s with nothing left (tolerates a launcher handing off to the
        # game exe), or ~20s with only windowless processes (games that linger after quitting).
        while not self.cancelled and gone_for < 6 and windowless_for < 20:
            time.sleep(2)
            self._scan()  # pick up windows from the real game exe after a hand-off
            status = self._status()
            if status == 'window':
                gone_for = windowless_for = 0
                last_window = time.time()
            else:
                windowless_for += 2
                gone_for = gone_for + 2 if status == 'gone' else 0
            if status != getattr(self, '_last_status', None):
                log.info('status: %s (tracking %s)', status, self._describe())
                self._last_status = status
                self.on_status(status)
        if self.cancelled:
            log.info('session replaced by a new launch')
            return
        log.info('game closed (%s); returning to the launcher', 'nothing left' if gone_for >= 6 else 'only windowless processes left')
        self.on_exited(int(last_window - started))

    def _describe(self):
        names = []
        for pid, (_, launcher) in self.procs.items():
            info = _process_info(pid)
            names.append(f"{os.path.basename(info[0]) if info else pid}{' (launcher)' if launcher else ''}")
        return ', '.join(names) or 'nothing'


def bring_to_front(title):
    hwnd = user32.FindWindowW(None, title)
    if not hwnd:
        return
    # Windows only lets the foreground process steal focus; a synthetic Alt tap satisfies that rule.
    _focus(hwnd)  # restores it too, but only if minimised: restoring a full-screen window would shrink it


def is_minimized(title):
    hwnd = user32.FindWindowW(None, title)
    return bool(hwnd and user32.IsIconic(hwnd))


def place_behind(title, other):
    """Put our window directly under another one in the z-order, without activating it, so it's what
    shows when that window closes. False if either window is gone."""
    hwnd = user32.FindWindowW(None, title)
    if not hwnd or not other or not user32.IsWindow(other) or hwnd == other:
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 4)  # SW_SHOWNOACTIVATE
    SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x1, 0x2, 0x10
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    return bool(user32.SetWindowPos(hwnd, other, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE))


def set_app_id(app_id):
    """Give the process its own taskbar identity, so Windows shows our icon instead of Python's."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except (AttributeError, OSError):
        pass


def set_window_icon(title, ico_path):
    hwnd = user32.FindWindowW(None, title)
    if not hwnd or not os.path.exists(ico_path):
        return
    user32.LoadImageW.restype = wintypes.HANDLE
    user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    for which, metric in ((1, 11), (0, 49)):  # ICON_BIG / SM_CXICON, ICON_SMALL / SM_CXSMICON
        size = user32.GetSystemMetrics(metric)
        icon = user32.LoadImageW(None, ico_path, 1, size, size, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
        if icon:
            user32.SendMessageW(hwnd, 0x80, which, icon)  # WM_SETICON


def launch(spec):
    if spec['type'] == 'uri':
        os.startfile(spec['target'])
    else:
        subprocess.Popen(spec['target'], cwd=spec.get('cwd') or None,
                         creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)


def power(action):
    if action == 'shutdown':
        subprocess.Popen(['shutdown', '/s', '/t', '0'], creationflags=subprocess.CREATE_NO_WINDOW)
    elif action == 'restart':
        subprocess.Popen(['shutdown', '/r', '/t', '0'], creationflags=subprocess.CREATE_NO_WINDOW)
    elif action == 'sleep':
        ctypes.WinDLL('powrprof').SetSuspendState(False, False, False)
