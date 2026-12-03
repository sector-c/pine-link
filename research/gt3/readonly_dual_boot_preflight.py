"""Read-only dual-console GT3 USA v1.10 cold-boot admission check.

For locally owned, disposable Linux PCSX2 processes. No guest writes, no
installation, and no promise that a successful boot check is a linked race.
Use this before any experimental CORE patch, guest installer, or native host.
"""
import argparse
import json
import os
from pathlib import Path
import socket
import struct

IDENTITY = ('pbpx-95503', '8aa991b0', '1.10')
# Exact original GT3 USA v1.10 pre-i.LINK memory-state sentinels.
SENTINELS = {
    0x001152CC: 0x0C0453F0,  # original JAL ArcadeControl::runILink
    0x001152D0: 0x0200202D,  # original JAL delay slot
    0x003531D0: 0x004B2C0C,  # original global heap limit pointer
    0x003531C8: 0x004B2C10,  # original global heap arena pointer
    0x00352CB4: 0,
    0x00352CC0: 0,
    0x004AB238: 0,
    0x004AB23C: 0,
}
DRIVER_PTR = 0x00352CB8


class PreflightRejected(RuntimeError):
    """A read-only admission check failed; guest state was never changed."""


def _recv_exact(sock, n):
    data = bytearray()
    while len(data) != n:
        piece = sock.recv(n - len(data))
        if not piece:
            raise PreflightRejected('PINE socket closed during read')
        data.extend(piece)
    return bytes(data)


def _call(sock, command):
    sock.sendall(struct.pack('<I', len(command) + 4) + command)
    count, = struct.unpack('<I', _recv_exact(sock, 4))
    if not 5 <= count <= 65536:
        raise PreflightRejected('invalid PINE packet length')
    raw = _recv_exact(sock, count - 4)
    if raw[0] != 0:
        raise PreflightRejected(f'PINE reply error {raw[0]}')
    return raw[1:]


def _info(sock):
    raw = _call(sock, b'\x0c\x0d\x0e\x0f')
    fields = []
    index = 0
    for _ in range(3):
        if len(raw) - index < 4:
            raise PreflightRejected('short PINE identity header')
        size, = struct.unpack_from('<I', raw, index)
        index += 4
        if not 1 <= size <= 1024 or len(raw) - index < size or raw[index+size-1] != 0:
            raise PreflightRejected('invalid PINE identity field')
        try:
            fields.append(raw[index:index+size-1].decode('ascii').lower())
        except UnicodeDecodeError as exc:
            raise PreflightRejected('non-ASCII PINE identity') from exc
        index += size
    if len(raw) - index != 4:
        raise PreflightRejected('malformed PINE VM status')
    return tuple(fields), struct.unpack_from('<I', raw, index)[0]


def _words(sock, addresses):
    command = b''.join(struct.pack('<BI', 2, a) for a in addresses)
    raw = _call(sock, command)
    if len(raw) != 4 * len(addresses):
        raise PreflightRejected('short PINE read-only memory response')
    return struct.unpack('<' + 'I' * len(addresses), raw)


def inspect_guest(path, expected_pid, *, connector=None):
    """Inspect one owned running GT3 process without writing to guest RAM."""
    if os.name != 'posix' or not hasattr(socket, 'SO_PEERCRED'):
        raise PreflightRejected('Linux Unix SO_PEERCRED required')
    if type(expected_pid) is not int or expected_pid <= 0:
        raise PreflightRejected('positive owned PID required')
    path = str(path)
    if not path:
        raise PreflightRejected('explicit Unix socket path required')
    sock = connector(path) if connector is not None else socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        if sock.family != socket.AF_UNIX:
            raise PreflightRejected('private Unix PINE socket required')
        sock.settimeout(5)
        if connector is None:
            sock.connect(path)
        pid, uid, gid = struct.unpack('3i', sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        if pid != expected_pid:
            raise PreflightRejected(f'PINE owner PID {pid} != expected process {expected_pid}')
        identity, vm_state = _info(sock)
        if identity != IDENTITY or vm_state != 0:
            raise PreflightRejected('not original running GT3 USA v1.10')
        addresses = (*SENTINELS, DRIVER_PTR)
        values = _words(sock, addresses)
        snapshot = dict(zip(addresses, values))
        for address, required in SENTINELS.items():
            if snapshot[address] != required:
                raise PreflightRejected(f'original memory changed at {address:#010x}: {snapshot[address]:#010x}')
        if snapshot[DRIVER_PTR] == 0:
            raise PreflightRejected('original network driver pointer not initialized')
        return {
            'pid': pid,
            'identity': list(identity),
            'vm_state': vm_state,
            'original_prelink_sentinels_verified': True,
            'read_only': True,
            'socket_path': path,
            'memory_words': {f'{k:#010x}': f'{v:#010x}' for k, v in snapshot.items()},
        }
    except (OSError, ValueError, struct.error) as exc:
        raise PreflightRejected(f'PINE admission failed: {exc}') from exc
    finally:
        sock.close()


def check_cohort(peers, *, connector=None):
    """Return evidence only if every original guest independently passes."""
    peers = tuple(peers)
    if not 2 <= len(peers) <= 8:
        raise PreflightRejected('2..8 independently owned PINE guests required')
    if len({str(p) for p, _ in peers}) != len(peers) or len({pid for _, pid in peers}) != len(peers):
        raise PreflightRejected('duplicate socket or owned process PID')
    checked = [inspect_guest(path, pid, connector=connector) for path, pid in peers]
    return {
        'scope': 'two independent unmodified original GT3 USA v1.10 boots, not linked race',
        'guests': checked,
        'guest_count': len(checked),
        'original_dual_boot_verified': True,
        'linked_race_verified': False,
        'production_qualified': False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--peer', action='append', required=True, metavar='SOCKET:PID',
                        help='repeat 2..8 times; PID must match Linux PINE SO_PEERCRED')
    parser.add_argument('--report', type=Path, help='optional JSON output path')
    args = parser.parse_args(argv)
    peers = []
    for spec in args.peer:
        try:
            path, pid = spec.rsplit(':', 1)
            peers.append((path, int(pid)))
        except ValueError as exc:
            parser.error(f'invalid --peer SOCKET:PID: {spec}')
    try:
        result = check_cohort(peers)
    except PreflightRejected as exc:
        parser.exit(2, f'GT3 cold-boot preflight rejected: {exc}\n')
    output = json.dumps(result, indent=2) + '\n'
    if args.report:
        args.report.write_text(output, encoding='utf-8')
    print(output, end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
