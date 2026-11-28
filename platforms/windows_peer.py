"""Read-only ownership evidence for an explicitly connected IPv4 loopback socket.

A TCP table snapshot is not a durable ownership lease or guest authorization.
This diagnostic is deliberately not wired into managed admission.
"""
import os
import socket
import struct
import sys

from .windows_native import process_identity


def _established_rows():
    if sys.platform != 'win32':
        return ()
    import ctypes as c
    from ctypes import wintypes as w
    api = c.WinDLL('iphlpapi').GetExtendedTcpTable
    api.argtypes = [w.LPVOID, c.POINTER(w.DWORD), w.BOOL, w.ULONG, c.c_int, w.ULONG]
    api.restype = w.DWORD
    size = w.DWORD(0)
    # TCP_TABLE_OWNER_PID_CONNECTIONS = 4. Bound size and retries.
    if api(None, c.byref(size), False, socket.AF_INET, 4, 0) != 122:
        return ()
    for _ in range(4):
        capacity = size.value
        if not 4 <= capacity <= 16 * 1024 * 1024:
            return ()
        buffer = c.create_string_buffer(capacity)
        result = api(buffer, c.byref(size), False, socket.AF_INET, 4, 0)
        if result == 122:
            continue
        if result != 0 or not 4 <= size.value <= capacity:
            return ()
        return _parse_table(buffer.raw[:size.value])
    return ()


def _parse_table(data):
    if len(data) < 4:
        return ()
    count, = struct.unpack_from('<I', data)
    if count > (len(data) - 4) // 24:
        return ()
    rows = []
    for i in range(count):
        state, local, lp, remote, rp, pid = struct.unpack_from('<6I', data, 4 + i * 24)
        if state != 5 or not pid:
            continue
        rows.append((socket.inet_ntoa(struct.pack('<I', local)), socket.ntohs(lp & 0xffff),
                     socket.inet_ntoa(struct.pack('<I', remote)), socket.ntohs(rp & 0xffff), pid))
    return tuple(rows)


def _endpoints(connection):
    if connection.family != socket.AF_INET or connection.type & 0xf != socket.SOCK_STREAM:
        return None
    local, remote = connection.getsockname(), connection.getpeername()
    if local[0] != '127.0.0.1' or remote[0] != '127.0.0.1' or local == remote:
        return None
    if not all(0 < endpoint[1] <= 65535 for endpoint in (local, remote)):
        return None
    return local, remote


def _peer_pid(rows, local, remote):
    # Require both directions, with the local half owned by this process.
    forward = [r[4] for r in rows if r[:4] == (*local, *remote)]
    reverse = [r[4] for r in rows if r[:4] == (*remote, *local)]
    if forward != [os.getpid()] or len(reverse) != 1 or not reverse[0]:
        return None
    return reverse[0]


def observe_peer(connection, *, rows=_established_rows, identity=process_identity):
    """Return corroborated process identity or None; never authorize writes."""
    try:
        endpoints = _endpoints(connection)
        if endpoints is None:
            return None
        pid = _peer_pid(rows(), *endpoints)
        if pid is None:
            return None
        first = identity(pid)
        if first is None or first.pid != pid:
            return None
        if _peer_pid(rows(), *endpoints) != pid or _endpoints(connection) != endpoints:
            return None
        return first if identity(pid) == first else None
    except (OSError, ValueError, OverflowError, struct.error):
        return None
