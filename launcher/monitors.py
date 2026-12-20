"""List connected displays with their real names (e.g. "LG TV SSCR2") and positions."""
import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL('user32')

QDC_ONLY_ACTIVE_PATHS = 2
GET_SOURCE_NAME, GET_TARGET_NAME = 1, 2


class LUID(ctypes.Structure):
    _fields_ = [('LowPart', wintypes.DWORD), ('HighPart', wintypes.LONG)]


class PATH_SOURCE(ctypes.Structure):
    _fields_ = [('adapterId', LUID), ('id', ctypes.c_uint32), ('modeInfoIdx', ctypes.c_uint32),
                ('statusFlags', ctypes.c_uint32)]


class PATH_TARGET(ctypes.Structure):
    _fields_ = [('adapterId', LUID), ('id', ctypes.c_uint32), ('modeInfoIdx', ctypes.c_uint32),
                ('outputTechnology', ctypes.c_uint32), ('rotation', ctypes.c_uint32),
                ('scaling', ctypes.c_uint32), ('refreshNum', ctypes.c_uint32), ('refreshDen', ctypes.c_uint32),
                ('scanLineOrdering', ctypes.c_uint32), ('targetAvailable', wintypes.BOOL),
                ('statusFlags', ctypes.c_uint32)]


class PATH_INFO(ctypes.Structure):
    _fields_ = [('sourceInfo', PATH_SOURCE), ('targetInfo', PATH_TARGET), ('flags', ctypes.c_uint32)]


class HEADER(ctypes.Structure):
    _fields_ = [('type', ctypes.c_uint32), ('size', ctypes.c_uint32), ('adapterId', LUID), ('id', ctypes.c_uint32)]


class SOURCE_NAME(ctypes.Structure):
    _fields_ = [('header', HEADER), ('viewGdiDeviceName', ctypes.c_wchar * 32)]


class TARGET_NAME(ctypes.Structure):
    _fields_ = [('header', HEADER), ('flags', ctypes.c_uint32), ('outputTechnology', ctypes.c_uint32),
                ('edidManufactureId', ctypes.c_uint16), ('edidProductCodeId', ctypes.c_uint16),
                ('connectorInstance', ctypes.c_uint32), ('monitorFriendlyDeviceName', ctypes.c_wchar * 64),
                ('monitorDevicePath', ctypes.c_wchar * 128)]


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [('cbSize', wintypes.DWORD), ('rcMonitor', wintypes.RECT), ('rcWork', wintypes.RECT),
                ('dwFlags', wintypes.DWORD), ('szDevice', ctypes.c_wchar * 32)]


def _friendly_names():
    """{'\\\\.\\DISPLAY1': 'LG ULTRAGEAR', ...} via the DisplayConfig API."""
    names = {}
    n_paths, n_modes = ctypes.c_uint32(), ctypes.c_uint32()
    if user32.GetDisplayConfigBufferSizes(QDC_ONLY_ACTIVE_PATHS, ctypes.byref(n_paths), ctypes.byref(n_modes)):
        return names
    paths = (PATH_INFO * n_paths.value)()
    modes = (ctypes.c_byte * (64 * max(n_modes.value, 1)))()
    if user32.QueryDisplayConfig(QDC_ONLY_ACTIVE_PATHS, ctypes.byref(n_paths), paths,
                                 ctypes.byref(n_modes), modes, None):
        return names
    for p in paths[:n_paths.value]:
        src = SOURCE_NAME()
        src.header = HEADER(GET_SOURCE_NAME, ctypes.sizeof(SOURCE_NAME), p.sourceInfo.adapterId, p.sourceInfo.id)
        tgt = TARGET_NAME()
        tgt.header = HEADER(GET_TARGET_NAME, ctypes.sizeof(TARGET_NAME), p.targetInfo.adapterId, p.targetInfo.id)
        if user32.DisplayConfigGetDeviceInfo(ctypes.byref(src)) or user32.DisplayConfigGetDeviceInfo(ctypes.byref(tgt)):
            continue
        if tgt.monitorFriendlyDeviceName:
            names[src.viewGdiDeviceName] = tgt.monitorFriendlyDeviceName
    return names


def device_of_window(title):
    """GDI device name (\\\\.\\DISPLAYn) of the monitor a window is mostly on."""
    user32.FindWindowW.restype = wintypes.HWND
    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    hwnd = user32.FindWindowW(None, title)
    if not hwnd:
        return None
    hmon = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
    info = MONITORINFOEXW()
    info.cbSize = ctypes.sizeof(MONITORINFOEXW)
    return info.szDevice if user32.GetMonitorInfoW(hmon, ctypes.byref(info)) else None


def list_monitors():
    names = _friendly_names()
    out = []
    MONITORENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
                                         ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def cb(hmon, hdc, rect, data):
        info = MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(MONITORINFOEXW)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
            r = info.rcMonitor
            out.append({
                'device': info.szDevice,
                'name': names.get(info.szDevice) or f'Display {len(out) + 1}',
                'x': r.left, 'y': r.top, 'width': r.right - r.left, 'height': r.bottom - r.top,
                'primary': bool(info.dwFlags & 1),
            })
        return True

    user32.EnumDisplayMonitors(None, None, MONITORENUMPROC(cb), 0)
    out.sort(key=lambda m: (not m['primary'], m['x'], m['y']))
    return out
