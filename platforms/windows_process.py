"""Retained, query-only Windows process handles and generation checks.

Opening a PID is observation, never proof that PiNE.LINK launched the process.
Use an explicit private Job Object for ownership. A retained handle refers to
one process object even after that process exits or its PID is recycled.
"""
import sys
from .base import UnsupportedPlatformError
from .windows_native import _api, identity_from_handle, process_identity

QUERY_AND_WAIT = 0x1000 | 0x100000  # QUERY_LIMITED_INFORMATION | SYNCHRONIZE


class WindowsProcessWatch:
    """A non-inheritable read-only lease on exactly one process generation."""

    def __init__(self, pid, handle, api, identity):
        self.pid = pid
        self._handle = handle
        self._api = api
        self.identity = identity

    @property
    def owned(self):
        # Never writable: observing an arbitrary PID cannot confer ownership.
        return False

    @property
    def generation(self):
        return self.identity.start_ticks

    @property
    def closed(self):
        return self._handle is None

    def alive(self):
        """Cheap per-operation liveness: the retained handle's process has not exited.

        One WaitForSingleObject(handle, 0) call. The retained handle refers to
        exactly one process object, so a recycled PID cannot satisfy this.
        It does not re-read the creation time; current() does that.
        """
        if self._handle is None:
            return False
        _, _, k = self._api
        return k.WaitForSingleObject(self._handle, 0) == 0x102

    def current(self):
        """Identity only while the original process handle is alive and unchanged."""
        if self._handle is None:
            return None
        observed = identity_from_handle(self._handle, self.pid, api=self._api)
        return self.identity if observed == self.identity else None

    def status(self, *, lookup=process_identity):
        """running, exited, replaced, unverified or closed; fail closed on errors."""
        if self.closed:
            return 'closed'
        # A failed wait is not evidence of exit. Only WAIT_OBJECT_0 is.
        _, _, k = self._api
        wait = k.WaitForSingleObject(self._handle, 0)
        if wait not in (0, 0x102):
            return 'unverified'
        current = self.current() if wait == 0x102 else None
        try:
            latest = lookup(self.pid)
        except (OSError, ValueError):
            latest = None
        if latest is not None and latest != self.identity:
            return 'replaced'
        # The process can exit during the PID lookup; recheck the retained object.
        final_wait = k.WaitForSingleObject(self._handle, 0)
        if final_wait == 0:
            return 'exited'
        return ('running' if wait == final_wait == 0x102 and current is not None
                and latest == self.identity else 'unverified')

    def close(self):
        if self._handle is None:
            return
        c, _, k = self._api
        if not k.CloseHandle(self._handle):
            raise c.WinError(c.get_last_error())
        self._handle = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def open_process_watch(pid, *, api=None, expected=None):
    """Open a query/synchronize-only handle. Reject stale expected generations."""
    if type(pid) is not int or not 0 < pid <= 0xffffffff:
        return None
    if api is None:
        if sys.platform != 'win32':
            return None
        api = _api()
    c, _, k = api
    handle = k.OpenProcess(QUERY_AND_WAIT, False, pid)
    if not handle:
        return None
    watch = None
    try:
        identity = identity_from_handle(handle, pid, api=api)
        if identity is None or (expected is not None and identity != expected):
            return None
        watch = WindowsProcessWatch(pid, handle, api, identity)
        return watch
    finally:
        if watch is None:
            # A failed observation must never leak its opened handle.
            if not k.CloseHandle(handle):
                raise c.WinError(c.get_last_error())
