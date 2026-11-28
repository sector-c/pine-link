"""Fresh private-directory candidate for a caller-supplied trusted parent.

The parent must already be protected against replacement by other users.
This does not qualify existing emulator profiles or the managed launch path.
"""
import os
from pathlib import Path
import re
import stat
import sys

from .base import UnsupportedPlatformError


_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z')
_RESERVED = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)),
             *(f'LPT{i}' for i in range(1, 10))}


def child_path(parent, name):
    if not isinstance(name, str) or not _NAME.fullmatch(name) or name.upper() in _RESERVED:
        raise ValueError('profile name must be one non-reserved simple path component')
    parent = Path(parent)
    if not parent.is_absolute() or '..' in parent.parts:
        raise ValueError('absolute trusted parent required')
    for part in (*reversed(parent.parents), parent):
        info = part.lstat()
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError('profile parent must contain only directories')
        if getattr(info, 'st_file_attributes', 0) & 0x400:
            raise ValueError('reparse point in profile parent')
    return parent / name


def _native():
    if sys.platform != 'win32':
        raise UnsupportedPlatformError('private Windows directory requires native Windows')
    import ctypes as c
    from ctypes import wintypes as w
    k = c.WinDLL('kernel32', use_last_error=True)
    a = c.WinDLL('advapi32', use_last_error=True)
    def bind(dll, name, args, result):
        fn = getattr(dll, name)
        fn.argtypes, fn.restype = args, result
        return fn
    bind(k, 'GetCurrentProcess', [], w.HANDLE)
    bind(k, 'CloseHandle', [w.HANDLE], w.BOOL)
    bind(k, 'LocalFree', [w.HLOCAL], w.HLOCAL)
    bind(k, 'CreateDirectoryW', [w.LPCWSTR, w.LPVOID], w.BOOL)
    bind(a, 'OpenProcessToken', [w.HANDLE, w.DWORD, c.POINTER(w.HANDLE)], w.BOOL)
    bind(a, 'GetTokenInformation', [w.HANDLE, c.c_int, w.LPVOID, w.DWORD, c.POINTER(w.DWORD)], w.BOOL)
    bind(a, 'ConvertSidToStringSidW', [w.LPVOID, c.POINTER(w.LPWSTR)], w.BOOL)
    bind(a, 'GetFileSecurityW', [w.LPCWSTR, w.DWORD, w.LPVOID, w.DWORD, c.POINTER(w.DWORD)], w.BOOL)
    bind(a, 'GetSecurityDescriptorControl', [w.LPVOID, c.POINTER(w.WORD), c.POINTER(w.DWORD)], w.BOOL)
    bind(a, 'GetSecurityDescriptorDacl', [w.LPVOID, c.POINTER(w.BOOL), c.POINTER(w.LPVOID), c.POINTER(w.BOOL)], w.BOOL)
    bind(a, 'GetAce', [w.LPVOID, w.DWORD, c.POINTER(w.LPVOID)], w.BOOL)
    bind(a, 'ConvertStringSecurityDescriptorToSecurityDescriptorW',
         [w.LPCWSTR, w.DWORD, c.POINTER(w.LPVOID), c.POINTER(w.DWORD)], w.BOOL)
    return c, w, k, a


def _user_sid(c, w, k, a):
    token = w.HANDLE()
    if not a.OpenProcessToken(k.GetCurrentProcess(), 8, c.byref(token)):
        raise c.WinError(c.get_last_error())
    try:
        size = w.DWORD()
        a.GetTokenInformation(token, 1, None, 0, c.byref(size))
        if not 0 < size.value <= 65536:
            raise OSError('cannot size user token')
        buffer = c.create_string_buffer(size.value)
        if not a.GetTokenInformation(token, 1, buffer, size, c.byref(size)):
            raise c.WinError(c.get_last_error())
        # TOKEN_USER begins with SID_AND_ATTRIBUTES, whose first member is PSID.
        sid = c.cast(buffer, c.POINTER(w.LPVOID)).contents
        return _sid_text(c, w, k, a, sid)
    finally:
        k.CloseHandle(token)


def _sid_text(c, w, k, a, sid):
    text = w.LPWSTR()
    if not a.ConvertSidToStringSidW(sid, c.byref(text)):
        raise c.WinError(c.get_last_error())
    try:
        return text.value
    finally:
        k.LocalFree(c.cast(text, w.HLOCAL))


def inspect_dacl(path):
    """Return protected flag and explicit/inherited allow ACEs for diagnostics."""
    c, w, k, a = _native()
    size = w.DWORD()
    a.GetFileSecurityW(os.fspath(path), 4, None, 0, c.byref(size))
    if not 0 < size.value <= 65536:
        raise OSError('cannot size profile DACL')
    buffer = c.create_string_buffer(size.value)
    if not a.GetFileSecurityW(os.fspath(path), 4, buffer, size, c.byref(size)):
        raise c.WinError(c.get_last_error())
    control, revision = w.WORD(), w.DWORD()
    present, defaulted, acl = w.BOOL(), w.BOOL(), w.LPVOID()
    if not a.GetSecurityDescriptorControl(buffer, c.byref(control), c.byref(revision)):
        raise c.WinError(c.get_last_error())
    if not a.GetSecurityDescriptorDacl(buffer, c.byref(present), c.byref(acl), c.byref(defaulted)):
        raise c.WinError(c.get_last_error())
    if not present.value or not acl.value:
        raise ValueError('missing profile DACL')
    count = w.WORD.from_address(acl.value + 4).value
    entries = []
    for index in range(count):
        ace = w.LPVOID()
        if not a.GetAce(acl, index, c.byref(ace)):
            raise c.WinError(c.get_last_error())
        header = c.string_at(ace, 4)
        if header[0] != 0 or int.from_bytes(header[2:], 'little') < 12:
            raise ValueError('unexpected profile ACE type')
        mask = w.DWORD.from_address(ace.value + 4).value
        sid = _sid_text(c, w, k, a, w.LPVOID(ace.value + 8))
        entries.append((sid, mask, header[1]))
    return bool(control.value & 0x1000), tuple(entries)


def _descriptor_text(sid):
    if not re.fullmatch(r'S-1-(?:[0-9]+-)*[0-9]+', sid):
        raise ValueError('invalid token SID')
    # Protected DACL: no inherited broad ACEs; child objects inherit only
    # the current user's and LocalSystem's access rules.
    return f'O:{sid}D:P(A;OICI;FA;;;{sid})(A;OICI;FA;;;SY)'


def create_private_directory(parent, name):
    c, w, k, a = _native()
    path = child_path(parent, name)
    if str(path).startswith('\\\\'):
        raise ValueError('local profile directory required')
    sd = w.LPVOID()
    if not a.ConvertStringSecurityDescriptorToSecurityDescriptorW(
            _descriptor_text(_user_sid(c, w, k, a)), 1, c.byref(sd), None):
        raise c.WinError(c.get_last_error())
    class SecurityAttributes(c.Structure):
        _fields_ = [('length', w.DWORD), ('descriptor', w.LPVOID), ('inherit', w.BOOL)]
    try:
        attrs = SecurityAttributes(c.sizeof(SecurityAttributes), sd, False)
        # CREATE_DIRECTORY refuses an existing name; never adopt an existing ACL.
        if not k.CreateDirectoryW(os.fspath(path), c.byref(attrs)):
            raise c.WinError(c.get_last_error())
        return path
    finally:
        k.LocalFree(sd)
