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

kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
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
        code = wintypes.DWORD()
        if kernel32.GetExitCodeProcess(h, ctypes.byref(code)) and code.value != 259:  # STILL_ACTIVE
            return None  # it has exited, but another app (Steam, say) still holds on to it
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


# Store apps, whose windows are kept behind the launch screen while they start a game (see Cover).
STORE_APPS = {
    'steam.exe', 'steamwebhelper.exe', 'epicgameslauncher.exe', 'epicwebhelper.exe',
    'battle.net.exe', 'battle.net launcher.exe', 'agent.exe', 'eadesktop.exe', 'ealauncher.exe',
    'galaxyclient.exe', 'galaxyclient helper.exe', 'upc.exe', 'ubisoftconnect.exe', 'ubisoftgamelauncher.exe',
    'launcherpatcher.exe', 'socialclubhelper.exe', 'rockstarservice.exe', 'xboxpcapp.exe',
}


def _is_store_app(path):
    name = os.path.basename(path).lower()
    return name in STORE_APPS or (name == 'launcher.exe' and 'rockstar games' in path.lower())  # Rockstar's is plainly named


def _is_launcher(path):
    """A store app or a Windows/helper process, rather than a game."""
    name = os.path.basename(path).lower()
    if name == 'launcher.exe':
        return _is_store_app(path)  # any other launcher.exe is a game's own, with its own Play button
    return name in LAUNCHER_EXES or _is_store_app(path)


def store_windows():
    """Visible, not minimised windows of store apps: [(hwnd, exe name)]."""
    out = []
    for hwnd, pid in _app_windows():
        if user32.IsIconic(hwnd):
            continue
        info = _process_info(pid)
        if info and _is_store_app(info[0]):
            out.append((hwnd, os.path.basename(info[0])))
    return out


HWND_TOPMOST, HWND_NOTOPMOST = -1, -2
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.IsWindow.argtypes = [wintypes.HWND]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.MonitorFromWindow.restype = wintypes.HANDLE
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]


class _MonitorInfo(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('monitor', wintypes.RECT), ('work', wintypes.RECT), ('flags', wintypes.DWORD)]


user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MonitorInfo)]


def _set_z(hwnd, after):
    """Move a window in the z-order only: no resize, no move, no activation."""
    return bool(user32.SetWindowPos(hwnd, after, 0, 0, 0, 0, 0x1 | 0x2 | 0x10))  # NOSIZE | NOMOVE | NOACTIVATE


def _area(hwnd):
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return max(r.right - r.left, 0) * max(r.bottom - r.top, 0)


def _cloaked(hwnd):
    v = ctypes.c_int(0)
    ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), 14, ctypes.byref(v), 4)  # DWMWA_CLOAKED
    return bool(v.value)


def fills_screen(hwnd):
    """Whether a window takes up (nearly) its whole display."""
    if user32.IsIconic(hwnd):
        return False
    info = _MonitorInfo(size=ctypes.sizeof(_MonitorInfo))
    if not user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(info)):
        return True
    m = info.monitor
    return _area(hwnd) >= 0.9 * (m.right - m.left) * (m.bottom - m.top)


def _app_windows():
    """Visible, reasonably large (or minimised) top-level windows: [(hwnd, pid)]."""
    found = []
    own = os.getpid()

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):  # GW_OWNER: owned popups aren't main windows
            return True
        if user32.GetWindowLongW(hwnd, -20) & 0x80:  # WS_EX_TOOLWINDOW
            return True
        if _cloaked(hwnd):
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


class Cover:
    """Keeps the launcher's window above everything else: other apps, store launchers and the taskbar.

    It's on while a game starts, so only the launch screen shows, and again from the moment the game's
    window closes until a little after the launcher is back (store apps like to reopen then). If the
    user switches to another app themselves, it lets go.
    """
    GRACE = 1.5  # seconds after covering in which nothing may take over: Windows picks the next app when a game closes

    def __init__(self, title):
        self.title = title
        self.topmost = True  # False for a windowed launcher: it only comes to the front
        self.stores_before = set()  # store windows already open when the game was launched
        self.pushed_back = set()  # store windows that tried to take over
        self.let_go = False  # the user switched to another app while the screen was covered
        self._lock = threading.Lock()
        self._token = None  # identifies the running watch; None when off
        self._until = None

    @property
    def active(self):
        return self._token is not None

    def launching(self):
        """Cover the screen for a new launch."""
        self.stores_before = {h for h, _ in store_windows()}
        self.pushed_back = set()
        self.on()

    def on(self):
        hwnd = user32.FindWindowW(None, self.title)
        if not hwnd:
            return
        if not self.topmost:
            _focus(hwnd)
            return
        with self._lock:
            self._until, self.let_go = None, False
            token = self._token = object()
            _set_z(hwnd, HWND_TOPMOST)
        if user32.GetForegroundWindow() != hwnd:
            _focus(hwnd)
        threading.Thread(target=self._keep, args=(hwnd, token, time.time()), daemon=True).start()

    def returned(self, seconds):
        """The game is over: take the focus back from anything it left behind (a crash report, say) and
        cover for a little longer, as store apps like to reopen once their game has closed. Does nothing
        if the user has already moved on to another app."""
        if self.let_go:
            return
        self.on()
        self._until = time.time() + seconds

    def off(self, token=None):
        with self._lock:
            if token and token is not self._token:
                return
            self.let_go = bool(token and not self._until)  # only the watch itself passes its token
            if self._token is None:
                return
            self._token = None
            hwnd = user32.FindWindowW(None, self.title)
            if hwnd:
                _set_z(hwnd, HWND_NOTOPMOST)

    def _keep(self, hwnd, token, since):
        while self._token is token and user32.IsWindow(hwnd):
            now = time.time()
            if self._until and now >= self._until:
                self.off(token)
                return
            kind, other, created = _foreground(hwnd)
            if kind == 'store':
                if other not in self.pushed_back:
                    log.info('kept %s behind the launch screen', describe_foreground())
                self.pushed_back.add(other)
            if kind == 'app' and now - since > self.GRACE and (created < since or self._until):
                log.info('switched to %s; no longer covering the screen', describe_foreground())
                self.off(token)
                place_behind(self.title, other)  # letting go leaves us on top of the normal windows
                return
            if kind != 'system':  # leave Alt+Tab, the Start menu and admin prompts alone
                with self._lock:
                    if self._token is not token:
                        return
                    _set_z(hwnd, HWND_TOPMOST)
                    if kind in ('store', 'shell') or (kind == 'app' and created < since):
                        _focus(hwnd)
            time.sleep(0.1)


def _foreground(ours):
    """What has the foreground: (kind, hwnd, process creation time). Kinds: 'ours', 'store', 'shell' (the
    desktop, the taskbar or nothing at all), 'system' (Alt+Tab, Start, an admin prompt) or 'app'."""
    hwnd = user32.GetForegroundWindow()
    if hwnd == ours:
        return 'ours', hwnd, 0
    if not hwnd or not user32.IsWindowVisible(hwnd):
        return 'shell', hwnd, 0
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value == os.getpid():
        return 'ours', hwnd, 0  # one of our own dialogs
    info = _process_info(pid.value)
    if not info:
        return 'system', hwnd, 0
    name = os.path.basename(info[0]).lower()
    if _is_store_app(info[0]):
        return 'store', hwnd, info[1]
    if name == 'explorer.exe':
        cls = ctypes.create_unicode_buffer(80)
        user32.GetClassNameW(hwnd, cls, 80)
        if cls.value in ('Shell_TrayWnd', 'Shell_SecondaryTrayWnd', 'Progman', 'WorkerW'):
            return 'shell', hwnd, 0
        return ('app' if cls.value == 'CabinetWClass' else 'system'), hwnd, info[1]
    if name in ('searchhost.exe', 'shellexperiencehost.exe', 'startmenuexperiencehost.exe', 'textinputhost.exe',
                'consent.exe', 'lockapp.exe', 'logonui.exe', ''):
        return 'system', hwnd, info[1]
    return 'app', hwnd, info[1]


class GameSession:
    """Follows one launched game: steps the launcher aside when the game's window appears,
    and calls it back once every window the game opened has closed.

    "The game" is any process that opens a window after the launch (or runs from the
    game's install folder), so this works for Steam, Store, Battle.net and shortcut games
    alike, and survives a launcher handing off to the real game exe.

    With a cover, the launch screen stays over everything until the game's own window fills the screen.
    """
    current = None
    STORE_WAIT = 25    # seconds without a game before a store window that appeared is shown to the user
    SPLASH_WAIT = 5    # a smaller game window: a loading splash (kept covered), or a settings window after this long
    SETTLED = 20       # a window that closes sooner than this is probably a hand-off, not the end of the game

    def __init__(self, install_dir, on_started, on_exited, step_aside, launched_at=None, start_timeout=300, on_status=None,
                 cover=None, on_window_gone=None, on_failed=None):
        if GameSession.current:
            GameSession.current.cancel()
        GameSession.current = self
        self.t0 = (launched_at or time.time()) - 1
        self.install_dir = install_dir if install_dir and os.path.isdir(install_dir) and len(os.path.normpath(install_dir)) >= 6 else None
        self.on_started, self.on_exited, self.step_aside = on_started, on_exited, step_aside
        self.on_status = on_status or (lambda state: None)  # 'starting' / 'store' / 'playing'
        self.cover = cover
        # Called the moment the game's windows close, before it's certain the game is gone (that takes
        # a few seconds), with True if it looks like the end of the game and False if like a hand-off.
        self.on_window_gone = on_window_gone or (lambda settled: None)
        self.on_failed = on_failed or (lambda: None)  # no game window ever appeared
        self.windows = set()  # the game's own windows (not store apps'), as seen so far
        self.game_seen = False
        self.small_since = None
        self.start_timeout = start_timeout
        self.cancelled = False
        self.dismissed = False  # the user left the launch screen: don't take the screen over again while waiting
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
        """Track game windows; returns the best one as (hwnd, is_launcher): a real game's if any, the largest first."""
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
                info = (fresh[1], _is_launcher(fresh[0]))
                self.procs[pid] = info
                if not info[1] and self.adopt_until is None:
                    self.adopt_until = time.time() + 90  # time enough for a hand-off to the real game exe
            if not info[1]:
                self.game_seen = True
                self.windows.add(hwnd)
            rank = (not info[1], _area(hwnd))
            if best is None or rank > best[2]:
                best = (hwnd, info[1], rank)
        return best and best[:2]

    def _status(self):
        """'window' while the game has a window, 'process' if only windowless processes linger, else 'gone'."""
        counts = lambda launcher: not (launcher and self.game_seen)  # launchers count until the real game shows up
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

    def _ready(self, best):
        """Whether to step aside for this window now. Under the cover, that's once it fills the screen;
        a smaller one gets a few seconds first, as it's usually a loading splash."""
        if not best:
            self.small_since = None
            return False
        if not self.cover:
            return True
        if best[1]:
            return False  # only a store app's window so far
        if not self.cover.active or fills_screen(best[0]):
            return True
        self.small_since = self.small_since or time.time()
        return time.time() - self.small_since >= self.SPLASH_WAIT

    def focus(self):
        """Put the user back in the game, or in the store app it's waiting on."""
        alive = [h for h in self.windows if user32.IsWindow(h) and user32.IsWindowVisible(h)]
        target = max(alive, key=_area) if alive else next(iter(self._waiting_stores()), None)
        if not target:
            return False
        if alive:
            self.step_aside(target)
        _focus(target)
        return True

    def _run(self):
        try:
            self._follow()
        except Exception:
            log.exception('game session failed')
            if not self.cancelled:
                self.on_failed()
        finally:
            if GameSession.current is self:
                GameSession.current = None

    def _waiting_stores(self):
        """Store windows that appeared, or tried to take over, since the launch."""
        c = self.cover
        return [h for h, _ in store_windows() if c and (h not in c.stores_before or h in c.pushed_back)]

    def _wait_for_game(self):
        """The game's window, or None if it never came."""
        cover, now = self.cover, time.time()
        deadline, ask_at, asked = now + self.start_timeout, now + self.STORE_WAIT, False
        while not self.cancelled:
            best = self._scan()
            if self._ready(best):
                return best[0]
            now = time.time()
            if cover and not self.game_seen:
                if not asked and now > ask_at and cover.active and not self.dismissed:
                    waiting = self._waiting_stores()
                    # the game's process is already there: give it longer to open its window
                    slow = self.install_dir and now < ask_at + 35 and _running_in(self.install_dir)
                    if waiting and not slow:
                        log.info('no game yet; showing the store window')
                        asked = True
                        cover.off()
                        _focus(waiting[0])
                        self.on_status('store')
                # signed in, or updated: back to the launch screen, unless the user is in another app (a browser, to sign in)
                elif asked and not self._waiting_stores() and _foreground(None)[0] != 'app':
                    asked = False
                    deadline, ask_at = now + self.start_timeout, now + self.STORE_WAIT
                    if not self.dismissed:
                        cover.on()
                        self.on_status('starting')
            if now > deadline and not asked:  # while a store window is up, a long update may be running
                return None
            time.sleep(0.25 if cover else 1)

    def _follow(self):
        game = self._wait_for_game()
        if self.cancelled:
            return
        if not game:
            log.info('no game window appeared within %ss; giving up', self.start_timeout)
            self.on_failed()
            return
        started = last_window = time.time()
        log.info('game window up after %.1fs; tracking %s', started - self.t0, self._describe())
        self._enter(game)
        self.on_started()
        gone_for = windowless_for = 0.0
        away = False  # the game's windows closed and the launcher came forward
        last_check, last_status = time.time(), None
        # Back to the launcher after ~6s with nothing left (tolerates a launcher handing off to the
        # game exe), or ~20s with only windowless processes (games that linger after quitting); sooner
        # once the game has run for a minute, as hand-offs are over by then. The game's windows are
        # watched twenty times a second meanwhile, so the launcher covers the desktop the moment they close.
        while not self.cancelled:
            settled = last_window - started >= 60
            if gone_for >= (3 if settled else 6) or windowless_for >= (8 if settled else 20):
                break
            time.sleep(0.05)
            if not away and self.windows and not any(user32.IsWindow(h) and user32.IsWindowVisible(h) for h in self.windows):
                away, last_window = True, time.time()
                log.info('game window closed (foreground: %s); covering the screen', describe_foreground())
                self.on_window_gone(last_window - started >= self.SETTLED)
            now = time.time()
            if now - last_check < (0.3 if away else 2):  # a full look every 2s, more often once it's closed
                continue
            dt, last_check = now - last_check, now
            best = self._scan()  # pick up windows from the real game exe after a hand-off
            status = self._status()
            if status == 'window':
                gone_for = windowless_for = 0.0
                if away and best and not best[1]:
                    if self._ready(best):  # it was a hand-off: the game's new window goes in front
                        away = False
                        log.info('a new game window appeared; stepping aside again')
                        self._enter(best[0])
                        self.on_status('playing')
                elif not away:
                    last_window = now
            else:
                windowless_for += dt
                gone_for = gone_for + dt if status == 'gone' else 0.0
            if status != last_status:
                log.info('status: %s (tracking %s)', status, self._describe())
                last_status = status
        if self.cancelled:
            log.info('session replaced by a new launch')
            return
        log.info('game closed (%s); returning to the launcher', 'nothing left' if status == 'gone' else 'only windowless processes left')
        self.on_exited(int(last_window - started))

    def _enter(self, hwnd):
        """Hand the screen to the game's window."""
        self.small_since = None
        self.step_aside(hwnd)
        time.sleep(0.1)
        for _ in range(3):
            _focus(hwnd)
            time.sleep(0.15)
            if user32.GetForegroundWindow() == hwnd:
                break
        log.info('foreground: %s', describe_foreground())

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


def describe_foreground():
    """The foreground window's exe, for the log (not its title, which can be private)."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return 'nothing'
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    info = _process_info(pid.value)
    return os.path.basename(info[0]) if info else f'process {pid.value}'


def place_behind(title, other):
    """Put our window directly under another one in the z-order, without activating it, so it's what
    shows when that window closes. False if either window is gone or it couldn't be done."""
    hwnd = user32.FindWindowW(None, title)
    if not hwnd or not other or not user32.IsWindow(other) or hwnd == other:
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 4)  # SW_SHOWNOACTIVATE
    if user32.GetWindowLongW(other, -20) & 0x8:  # WS_EX_TOPMOST: the top of the normal windows is right behind it
        return _set_z(hwnd, HWND_NOTOPMOST)
    # Windows refuses to place us after a window that runs as admin. Its next neighbour down that isn't
    # one will do, as long as nothing visible is skipped on the way.
    after = other
    for _ in range(200):
        if after == hwnd:
            return True  # already right behind it
        if _set_z(hwnd, after):
            return True
        after = user32.GetWindow(after, 2)  # GW_HWNDNEXT
        if not after:
            return False
        if after != hwnd and user32.IsWindowVisible(after) and not user32.IsIconic(after) and _area(after) > 0 and not _cloaked(after):
            # a visible window comes next: go right under it, then move it under us
            return _set_z(hwnd, after) and _set_z(after, hwnd)
    return False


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
