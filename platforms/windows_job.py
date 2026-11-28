"""Candidate owned Windows process-tree lifecycle, separate from emulator launch.

Assign a fresh child to a private kill-on-close job at creation time.
No existing process is adopted. The caller owns the returned handle.
"""
import math
import os
from pathlib import Path
import subprocess
import sys
import time

from .base import UnsupportedPlatformError


def _api():
    if sys.platform != 'win32':
        raise UnsupportedPlatformError('native Windows job requires Windows')
    import ctypes as c
    from ctypes import wintypes as w
    k = c.WinDLL('kernel32', use_last_error=True)
    class BasicLimits(c.Structure):
        _fields_ = [('per_process_time', c.c_longlong), ('per_job_time', c.c_longlong),
                    ('flags', w.DWORD), ('min_ws', c.c_size_t), ('max_ws', c.c_size_t),
                    ('active_limit', w.DWORD), ('affinity', c.c_size_t),
                    ('priority', w.DWORD), ('scheduling', w.DWORD)]
    class IoCounters(c.Structure):
        _fields_ = [(name, c.c_ulonglong) for name in ('read_ops', 'write_ops', 'other_ops',
                    'read_bytes', 'write_bytes', 'other_bytes')]
    class ExtendedLimits(c.Structure):
        _fields_ = [('basic', BasicLimits), ('io', IoCounters),
                    ('process_memory', c.c_size_t), ('job_memory', c.c_size_t),
                    ('peak_process', c.c_size_t), ('peak_job', c.c_size_t)]
    class Accounting(c.Structure):
        _fields_ = [('user', c.c_longlong), ('kernel', c.c_longlong),
                    ('period_user', c.c_longlong), ('period_kernel', c.c_longlong),
                    ('faults', w.DWORD), ('total', w.DWORD), ('active', w.DWORD),
                    ('terminated', w.DWORD)]
    class Startup(c.Structure):
        _fields_ = [('cb', w.DWORD), ('reserved', w.LPWSTR), ('desktop', w.LPWSTR),
                    ('title', w.LPWSTR), ('x', w.DWORD), ('y', w.DWORD),
                    ('xsize', w.DWORD), ('ysize', w.DWORD), ('xchars', w.DWORD),
                    ('ychars', w.DWORD), ('fill', w.DWORD), ('flags', w.DWORD),
                    ('show', w.WORD), ('reserved2_size', w.WORD), ('reserved2', w.LPVOID),
                    ('stdin', w.HANDLE), ('stdout', w.HANDLE), ('stderr', w.HANDLE)]
    class StartupEx(c.Structure):
        _fields_ = [('startup', Startup), ('attributes', w.LPVOID)]
    class ProcessInfo(c.Structure):
        _fields_ = [('process', w.HANDLE), ('thread', w.HANDLE), ('pid', w.DWORD), ('tid', w.DWORD)]
    def bind(name, args, result):
        fn = getattr(k, name)
        fn.argtypes, fn.restype = args, result
    bind('CreateJobObjectW', [w.LPVOID, w.LPCWSTR], w.HANDLE)
    bind('SetInformationJobObject', [w.HANDLE, c.c_int, w.LPVOID, w.DWORD], w.BOOL)
    bind('QueryInformationJobObject', [w.HANDLE, c.c_int, w.LPVOID, w.DWORD, w.LPVOID], w.BOOL)
    bind('CreateProcessW', [w.LPCWSTR, w.LPWSTR, w.LPVOID, w.LPVOID, w.BOOL, w.DWORD,
                           w.LPVOID, w.LPCWSTR, c.POINTER(StartupEx), c.POINTER(ProcessInfo)], w.BOOL)
    bind('InitializeProcThreadAttributeList', [w.LPVOID, w.DWORD, w.DWORD, c.POINTER(c.c_size_t)], w.BOOL)
    bind('UpdateProcThreadAttribute', [w.LPVOID, w.DWORD, c.c_size_t, w.LPVOID, c.c_size_t,
                                       w.LPVOID, w.LPVOID], w.BOOL)
    bind('DeleteProcThreadAttributeList', [w.LPVOID], None)
    bind('TerminateJobObject', [w.HANDLE, w.UINT], w.BOOL)
    bind('WaitForSingleObject', [w.HANDLE, w.DWORD], w.DWORD)
    bind('GetExitCodeProcess', [w.HANDLE, c.POINTER(w.DWORD)], w.BOOL)
    bind('CloseHandle', [w.HANDLE], w.BOOL)
    return c, w, k, ExtendedLimits, Accounting, StartupEx, ProcessInfo


def environment_block(overrides, *, inherited=None):
    """Merge case-insensitive Windows environment names without mutating the parent."""
    values = {}
    for source in (os.environ if inherited is None else inherited, overrides):
        for key, value in source.items():
            if (not isinstance(key, str) or not key or '=' in key or '\0' in key or
                    not isinstance(value, str) or '\0' in value):
                raise ValueError('invalid Windows environment entry')
            values[key.upper()] = value
    return '\0'.join(f'{key}={values[key]}' for key in sorted(values)) + '\0\0'


def _request_window_close(job):
    """Best effort WM_CLOSE, limited to visible top-level windows of the live root."""
    import ctypes as c
    from ctypes import wintypes as w
    identity = job.root_identity()
    if identity is None:
        return False
    u = c.WinDLL('user32', use_last_error=True)
    callback_type = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    u.EnumWindows.argtypes = [callback_type, w.LPARAM]
    u.EnumWindows.restype = w.BOOL
    u.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
    u.GetWindowThreadProcessId.restype = w.DWORD
    u.IsWindowVisible.argtypes = [w.HWND]
    u.IsWindowVisible.restype = w.BOOL
    u.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    u.PostMessageW.restype = w.BOOL
    requested = False

    @callback_type
    def visit(hwnd, _):
        nonlocal requested
        pid = w.DWORD()
        if (job.root_identity() == identity and u.IsWindowVisible(hwnd) and
                u.GetWindowThreadProcessId(hwnd, c.byref(pid)) and pid.value == identity.pid and
                job.root_identity() == identity):
            requested = bool(u.PostMessageW(hwnd, 0x0010, 0, 0)) or requested
        return True

    u.EnumWindows(visit, 0)
    return requested


class OwnedJob:
    def __init__(self, api, job, process, pid):
        self._api, self._job, self._process, self.pid = api, job, process, pid
        self._exit_code = None

    def active_count(self):
        if self._job is None:
            return 0
        c, _, k, _, Accounting, *_ = self._api
        info = Accounting()
        if not k.QueryInformationJobObject(self._job, 1, c.byref(info), c.sizeof(info), None):
            raise c.WinError(c.get_last_error())
        return info.active

    def root_identity(self):
        from .windows_native import identity_from_handle
        if self._process is None:
            return None
        return identity_from_handle(self._process, self.pid)

    def root_exit_code(self):
        c, w, k, *_ = self._api
        if self._process is None:
            if self._exit_code is not None:
                return self._exit_code
            raise RuntimeError('owned job is closed')
        status = k.WaitForSingleObject(self._process, 0)
        if status == 0x102:
            return None
        if status != 0:
            raise c.WinError(c.get_last_error())
        code = w.DWORD()
        if not k.GetExitCodeProcess(self._process, c.byref(code)):
            raise c.WinError(c.get_last_error())
        return code.value

    def close(self, timeout=10, *, grace=2, capture_exit=False):
        """Request graceful root close, then terminate only the private job."""
        if not math.isfinite(timeout) or timeout < 0 or not math.isfinite(grace) or grace < 0:
            raise ValueError('finite nonnegative cleanup timeouts required')
        if self._job is None:
            return self._exit_code
        c, _, k, *_ = self._api
        if grace and self.active_count():
            try:
                requested = _request_window_close(self)
            except OSError:
                requested = False
            if requested:
                graceful_deadline = time.monotonic() + grace
                while self.active_count() and time.monotonic() < graceful_deadline:
                    time.sleep(min(.01, max(0, graceful_deadline - time.monotonic())))
        if self.active_count() and not k.TerminateJobObject(self._job, 1):
            raise c.WinError(c.get_last_error())
        deadline = time.monotonic() + timeout
        while self.active_count():
            if time.monotonic() >= deadline:
                raise TimeoutError('owned job cleanup unconfirmed; retain handle')
            time.sleep(.01)
        if capture_exit:
            self._exit_code = self.root_exit_code()
            if self._exit_code is None:
                raise RuntimeError('owned root exit unconfirmed')
        if self._process is not None:
            if not k.CloseHandle(self._process):
                raise c.WinError(c.get_last_error())
            self._process = None
        if not k.CloseHandle(self._job):
            raise c.WinError(c.get_last_error())
        self._job = None
        return self._exit_code


def launch_owned_job(command, *, cwd, env=None):
    """Launch explicit argv in an existing working directory; no shell or attach."""
    command = [os.fspath(item) for item in command]
    if not command or not Path(command[0]).is_absolute() or not Path(command[0]).is_file():
        raise ValueError('absolute executable file required')
    if not Path(cwd).is_absolute() or not Path(cwd).is_dir():
        raise ValueError('absolute existing working directory required')
    block = None if env is None else environment_block(env)
    api = _api()
    c, w, k, Limits, _, StartupEx, ProcessInfo = api
    job = k.CreateJobObjectW(None, None)
    if not job:
        raise c.WinError(c.get_last_error())
    info = ProcessInfo()
    transferred = False
    attributes = None
    initialized = False
    try:
        limits = Limits()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k.SetInformationJobObject(job, 9, c.byref(limits), c.sizeof(limits)):
            raise c.WinError(c.get_last_error())
        size = c.c_size_t()
        k.InitializeProcThreadAttributeList(None, 1, 0, c.byref(size))
        if not 0 < size.value <= 65536:
            raise OSError('cannot size process attribute list')
        attributes = c.create_string_buffer(size.value)
        if not k.InitializeProcThreadAttributeList(attributes, 1, 0, c.byref(size)):
            raise c.WinError(c.get_last_error())
        initialized = True
        jobs = (w.HANDLE * 1)(job)
        # PROC_THREAD_ATTRIBUTE_JOB_LIST, Windows 10+; assign before execution.
        if not k.UpdateProcThreadAttribute(attributes, 0, 0x0002000d,
                                           jobs, c.sizeof(jobs), None, None):
            raise c.WinError(c.get_last_error())
        startup = StartupEx(); startup.startup.cb = c.sizeof(startup)
        startup.attributes = c.cast(attributes, w.LPVOID)
        args = c.create_unicode_buffer(subprocess.list2cmdline(command))
        environment = None if block is None else c.create_unicode_buffer(block)
        flags = 0x00080000 | (0x00000400 if environment is not None else 0)
        if not k.CreateProcessW(command[0], args, None, None, False, flags, environment,
                                os.fspath(cwd), c.byref(startup), c.byref(info)):
            raise c.WinError(c.get_last_error())
        result = OwnedJob(api, job, info.process, info.pid)
        transferred = True
        return result
    finally:
        if initialized:
            k.DeleteProcThreadAttributeList(attributes)
        if info.thread:
            k.CloseHandle(info.thread)
        if not transferred:
            # The private job kills its members when the final handle closes.
            k.CloseHandle(job)
            if info.process:
                k.CloseHandle(info.process)
