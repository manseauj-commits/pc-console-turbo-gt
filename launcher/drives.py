"""Local drives: letter, label, capacity, free space and what kind of storage it is."""
import ctypes
import json
import shutil
import string
import subprocess
import threading

DRIVE_REMOVABLE, DRIVE_FIXED = 2, 3

_kinds = None            # {letter: (media, bus, model)}, read once: PowerShell takes about a second
_lock = threading.Lock()


def _media():
    """Map each drive letter to its physical disk's media type and bus."""
    global _kinds
    with _lock:
        if _kinds is not None:
            return _kinds
        ps = ("$pd = Get-PhysicalDisk; Get-Partition | ? DriveLetter | % { $p = $_; "
              "$d = $pd | ? DeviceId -eq \"$($p.DiskNumber)\"; "
              "[pscustomobject]@{L=[string]$p.DriveLetter; M=[string]$d.MediaType; B=[string]$d.BusType; N=[string]$d.FriendlyName} }"
              " | ConvertTo-Json -Compress")
        kinds = {}
        try:
            out = subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, text=True,
                                 timeout=15, creationflags=subprocess.CREATE_NO_WINDOW).stdout.strip()
            rows = json.loads(out) if out else []
            for r in rows if isinstance(rows, list) else [rows]:
                kinds[r['L'].upper()] = (r.get('M') or '', r.get('B') or '', r.get('N') or '')
        except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
            pass
        _kinds = kinds
        return kinds


def warm():
    _media()


def _label(root):
    buf = ctypes.create_unicode_buffer(261)
    ok = ctypes.windll.kernel32.GetVolumeInformationW(root, buf, 261, None, None, None, None, 0)
    return buf.value if ok else ''


def _kind(letter, drive_type):
    media, bus, model = _media().get(letter, ('', '', ''))
    bus, media = bus.lower(), media.lower()
    if bus in ('sd', 'mmc'):
        return 'sd'
    if bus == 'usb' or drive_type == DRIVE_REMOVABLE:
        return 'usb'
    if bus == 'nvme':
        return 'nvme'
    if media == 'ssd' or 'ssd' in model.lower():
        return 'ssd'
    if media == 'hdd':
        return 'hdd'
    return 'disk'


def list_drives():
    k32 = ctypes.windll.kernel32
    old = k32.SetErrorMode(1)   # no "insert a disk" popups for empty card readers
    out = []
    try:
        mask = k32.GetLogicalDrives()
        for i, letter in enumerate(string.ascii_uppercase):
            if not mask & (1 << i):
                continue
            root = letter + ':\\'
            dtype = k32.GetDriveTypeW(root)
            if dtype not in (DRIVE_FIXED, DRIVE_REMOVABLE):
                continue
            try:
                u = shutil.disk_usage(root)
            except OSError:
                continue
            if not u.total:
                continue
            out.append({'letter': letter, 'label': _label(root), 'kind': _kind(letter, dtype),
                        'total': u.total, 'free': u.free})
    finally:
        k32.SetErrorMode(old)
    return out
