"""Let chosen games start with admin rights without a UAC prompt every time.

Windows won't let a program approve a UAC prompt for you. The supported way to skip it is a
scheduled task set to run with the highest privileges: creating the task asks once, and
running it later doesn't ask at all. Each game the user opts in gets its own task, in a
"PC Console Turbo GT" folder of Task Scheduler, with no trigger: it only runs when the
launcher starts it.
"""
import ctypes
import os
import re
import subprocess
import tempfile
from ctypes import wintypes
from xml.sax.saxutils import escape

FOLDER = 'PC Console Turbo GT'
NO_WINDOW = subprocess.CREATE_NO_WINDOW
RUNNABLE = ('.exe', '.bat', '.cmd')


def task_name(game_id):
    return '\\' + FOLDER + '\\' + re.sub(r'[^A-Za-z0-9 _.-]+', '_', game_id)


def split_command(target):
    """'"C:\\x\\game.exe" -arg' -> ('C:\\x\\game.exe', '-arg')."""
    target = target.strip()
    if target.startswith('"'):
        end = target.find('"', 1)
        return target[1:end], target[end + 1:].strip()
    exe, _, args = target.partition(' ')
    return exe, args.strip()


def supported(spec):
    """Only games we start from their own exe can be elevated; store games start through their store app."""
    if not spec or spec.get('type') != 'cmd':
        return False
    exe, _ = split_command(spec['target'])
    return exe.lower().endswith(RUNNABLE) and os.path.isfile(exe)


def exists(game_id):
    r = subprocess.run(['schtasks', '/query', '/tn', task_name(game_id)], capture_output=True, creationflags=NO_WINDOW)
    return r.returncode == 0


def run(game_id):
    r = subprocess.run(['schtasks', '/run', '/tn', task_name(game_id)], capture_output=True, text=True, creationflags=NO_WINDOW)
    if r.returncode != 0:
        raise OSError((r.stderr or r.stdout).strip() or 'Task Scheduler refused to start the game')


def _task_xml(exe, args, cwd):
    user = os.environ.get('USERDOMAIN', '') + '\\' + os.environ.get('USERNAME', '')
    return f'''<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Started by PC Console Turbo GT, so this game runs as admin without a prompt.</Description></RegistrationInfo>
  <Principals>
    <Principal id="Author">
      <UserId>{escape(user)}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>HighestAvailable</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>false</StartWhenAvailable>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>4</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{escape(exe)}</Command>
      <Arguments>{escape(args)}</Arguments>
      <WorkingDirectory>{escape(cwd)}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
'''
# Priority 4 is normal priority: Task Scheduler's default (7) would run the game below normal.
# ExecutionTimeLimit PT0S: no limit; the default would kill the game after 72 hours.


class _ShellExecuteInfo(ctypes.Structure):
    _fields_ = [('cbSize', wintypes.DWORD), ('fMask', ctypes.c_ulong), ('hwnd', wintypes.HWND),
                ('lpVerb', wintypes.LPCWSTR), ('lpFile', wintypes.LPCWSTR), ('lpParameters', wintypes.LPCWSTR),
                ('lpDirectory', wintypes.LPCWSTR), ('nShow', ctypes.c_int), ('hInstApp', wintypes.HINSTANCE),
                ('lpIDList', ctypes.c_void_p), ('lpClass', wintypes.LPCWSTR), ('hkeyClass', wintypes.HKEY),
                ('dwHotKey', wintypes.DWORD), ('hIcon', wintypes.HANDLE), ('hProcess', wintypes.HANDLE)]


def _run_as_admin(exe, params):
    """Run a command elevated (this shows the UAC prompt) and wait for it. Returns its exit code."""
    info = _ShellExecuteInfo(cbSize=ctypes.sizeof(_ShellExecuteInfo), fMask=0x40,  # SEE_MASK_NOCLOSEPROCESS
                             lpVerb='runas', lpFile=exe, lpParameters=params, nShow=0)
    if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(info)):
        err = ctypes.GetLastError()
        raise PermissionError('You said no to the Windows prompt' if err == 1223 else f'Windows error {err}')
    kernel32 = ctypes.windll.kernel32
    kernel32.WaitForSingleObject(info.hProcess, 120_000)
    code = wintypes.DWORD()
    kernel32.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
    kernel32.CloseHandle(info.hProcess)
    return code.value


def create(game_id, spec):
    """Create (or refresh) the game's task. Shows the UAC prompt once."""
    exe, args = split_command(spec['target'])
    cwd = spec.get('cwd') or os.path.dirname(exe)
    fd, path = tempfile.mkstemp(suffix='.xml')
    try:
        with os.fdopen(fd, 'w', encoding='utf-16') as f:
            f.write(_task_xml(exe, args, cwd))
        code = _run_as_admin('schtasks.exe', f'/create /tn "{task_name(game_id)}" /xml "{path}" /f')
    finally:
        os.remove(path)
    if code != 0 or not exists(game_id):
        raise OSError('Task Scheduler could not save the setting')


def forget(game_id):
    """Best-effort clean-up when a game leaves the launcher; never prompts."""
    subprocess.run(['schtasks', '/delete', '/tn', task_name(game_id), '/f'], capture_output=True, creationflags=NO_WINDOW)


def remove(game_id):
    """Delete the game's task. Tries quietly first; if Windows wants admin rights for it, that asks."""
    if not exists(game_id):
        return
    subprocess.run(['schtasks', '/delete', '/tn', task_name(game_id), '/f'], capture_output=True, creationflags=NO_WINDOW)
    if not exists(game_id):
        return
    code = _run_as_admin('schtasks.exe', f'/delete /tn "{task_name(game_id)}" /f')
    if code != 0 and exists(game_id):
        raise OSError('Task Scheduler could not remove the setting')
