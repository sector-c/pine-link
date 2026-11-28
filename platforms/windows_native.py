"""Small Win32 primitives; imported lazily, with no emulator access."""
import os
import sys
from .process import ProcessIdentity
from .base import UnsupportedPlatformError


def _api():
    if sys.platform != 'win32':
        raise UnsupportedPlatformError('native Win32 API requires Windows')
    import ctypes as c
    from ctypes import wintypes as w
    k = c.WinDLL('kernel32', use_last_error=True)
    def bind(name, args, result):
        fn = getattr(k, name)
        fn.argtypes, fn.restype = args, result
        return fn
    bind('OpenProcess', [w.DWORD, w.BOOL, w.DWORD], w.HANDLE)
    bind('GetProcessTimes', [w.HANDLE] + [c.POINTER(w.FILETIME)] * 4, w.BOOL)
    bind('WaitForSingleObject', [w.HANDLE, w.DWORD], w.DWORD)
    bind('CloseHandle', [w.HANDLE], w.BOOL)
    bind('CreateFileW', [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE], w.HANDLE)
    bind('GetFileInformationByHandle', [w.HANDLE, w.LPVOID], w.BOOL)
    bind('GetFileType', [w.HANDLE], w.DWORD)
    return c, w, k


def process_identity(pid):
    if type(pid) is not int or not 0 < pid <= 0xffffffff:
        return None
    if sys.platform != 'win32':
        return None
    c, w, k = _api()
    # Query and synchronize only; no memory or termination access.
    handle = k.OpenProcess(0x1000 | 0x100000, False, pid)
    if not handle:
        return None
    try:
        return identity_from_handle(handle, pid, api=(c, w, k))
    finally:
        k.CloseHandle(handle)


def identity_from_handle(handle, pid, *, api=None):
    """Query the original owned process handle, without reopening a PID."""
    c, w, k = _api() if api is None else api
    creation, exit_time, kernel, user = (w.FILETIME() for _ in range(4))
    if not k.GetProcessTimes(handle, *(c.byref(t) for t in (creation, exit_time, kernel, user))):
        return None
    if k.WaitForSingleObject(handle, 0) != 0x102:
        return None
    ticks = (creation.dwHighDateTime << 32) | creation.dwLowDateTime
    # FILETIME is absolute, unlike Linux's boot-relative start ticks.
    return ProcessIdentity(pid, ticks, 'windows-filetime') if ticks else None


class ProfileLock:
    """Exclusive handle to a regular lock file in an already trusted directory."""
    def __init__(self, handle, api):
        self._handle = handle
        self._api = api

    def close(self):
        if self._handle is None:
            return
        c, _, k = self._api
        if not k.CloseHandle(self._handle):
            raise c.WinError(c.get_last_error())
        self._handle = None


def lock_profile(path):
    c, w, k = _api()
    # OPEN_ALWAYS, share mode zero, OPEN_REPARSE_POINT. Do not follow the final link.
    handle = k.CreateFileW(os.path.abspath(os.fspath(path)), 0x80000000 | 0x40000000,
                           0, None, 4, 0x00200000 | 0x80, None)
    if handle in (None, c.c_void_p(-1).value):
        error = c.get_last_error()
        if error in (32, 33):
            raise BlockingIOError(error, 'profile lock already held', os.fspath(path))
        raise c.WinError(error)
    lock = ProfileLock(handle, (c, w, k))
    try:
        class FileInfo(c.Structure):
            _fields_ = [('attributes', w.DWORD), ('creation', w.FILETIME),
                        ('access', w.FILETIME), ('write', w.FILETIME),
                        ('volume', w.DWORD), ('size_high', w.DWORD),
                        ('size_low', w.DWORD), ('links', w.DWORD),
                        ('index_high', w.DWORD), ('index_low', w.DWORD)]
        info = FileInfo()
        if not k.GetFileInformationByHandle(handle, c.byref(info)):
            raise c.WinError(c.get_last_error())
        if k.GetFileType(handle) != 1 or info.attributes & (0x10 | 0x400) or info.links != 1:
            raise ValueError('profile lock must be a regular non-reparse single-link file')
        return lock
    except BaseException:
        lock.close()
        raise
