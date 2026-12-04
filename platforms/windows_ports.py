"""WIN-04 local listener discovery and exclusive port reservations.

A listener is a candidate, never proof of an established connection or
permission to write. Only explicit IPv4 loopback ports are considered.
"""
import socket
import struct
import sys
from contextlib import ExitStack
from .windows_native import process_identity


def _parse_listeners(data):
    if len(data) < 4:
        return ()
    count, = struct.unpack_from('<I', data)
    if count > (len(data) - 4) // 24:
        return ()
    result = []
    for i in range(count):
        state, addr, port, _, _, pid = struct.unpack_from('<6I', data, 4 + i * 24)
        if state == 2:
            result.append((socket.inet_ntoa(struct.pack('<I', addr)),
                           socket.ntohs(port & 0xffff), pid))
    return tuple(result)


def _listener_rows():
    return listener_table() or ()


def listener_table():
    """IPv4 listener rows, or None when the table cannot be read.

    None means unknown: callers must fall back to their previous behavior
    rather than treat every port as closed.
    """
    if sys.platform != 'win32':
        return None
    try:
        rows = _read_listener_table()
    except (OSError, AttributeError, ValueError):
        return None
    # A Windows host always has some listener; an empty parse is suspect.
    return rows or None


def _read_listener_table():
    import ctypes as c
    from ctypes import wintypes as w
    api = c.WinDLL('iphlpapi').GetExtendedTcpTable
    api.argtypes = [w.LPVOID, c.POINTER(w.DWORD), w.BOOL, w.ULONG, c.c_int, w.ULONG]
    api.restype = w.DWORD
    size = w.DWORD(0)
    # TCP_TABLE_OWNER_PID_LISTENER
    if api(None, c.byref(size), False, socket.AF_INET, 3, 0) != 122:
        return None
    for _ in range(4):
        capacity = size.value
        if not 4 <= capacity <= 16 * 1024 * 1024:
            return None
        buf = c.create_string_buffer(capacity)
        status = api(buf, c.byref(size), False, socket.AF_INET, 3, 0)
        if status == 122:
            continue
        if status != 0 or not 4 <= size.value <= capacity:
            return None
        return _parse_listeners(buf.raw[:size.value])
    return None


def discover_listener(port, *, expected, rows=_listener_rows, identity=process_identity):
    """Return expected generation only for an unambiguous loopback listener.

    Reject wildcard bind, duplicate rows, unrelated owner, or generation drift.
    This does not connect, enumerate arbitrary ports, or confer ownership.
    """
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('invalid explicit PINE port')
    if expected is None:
        return None
    def matches():
        candidates = [(addr, pid) for addr, p, pid in rows()
                      if p == port and addr in ('127.0.0.1', '0.0.0.0')]
        return candidates == [('127.0.0.1', expected.pid)]
    try:
        if not matches() or identity(expected.pid) != expected:
            return None
        if not matches() or identity(expected.pid) != expected:
            return None
        return expected
    except (OSError, ValueError, RuntimeError, struct.error):
        return None


class PortReservations:
    """Hold distinct ephemeral loopback ports until explicit per-port handoff.

    Release and emulator bind cannot be atomic with stock PCSX2. The caller
    must reverify the intended listener and established peer after launching.
    Never treat a reservation as ownership of a future listener.
    """
    def __init__(self, count, *, socket_factory=socket.socket):
        if type(count) is not int or not 1 <= count <= 8:
            raise ValueError('one to eight reservations required')
        self._stack = ExitStack()
        self._sockets = {}
        try:
            for _ in range(count):
                sock = self._stack.enter_context(socket_factory(socket.AF_INET, socket.SOCK_STREAM))
                if sys.platform == 'win32':
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
                if not 1 <= port <= 65535 or port in self._sockets:
                    raise RuntimeError('invalid or duplicate reserved port')
                self._sockets[port] = sock
        except BaseException:
            self.close()
            raise

    @property
    def ports(self):
        return tuple(self._sockets)

    def release(self, port):
        if port not in self._sockets:
            raise ValueError('port not reserved')
        self._sockets[port].close()
        del self._sockets[port]

    def close(self):
        self._stack.close()
        self._sockets.clear()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
