"""Read-only stock PCSX2 probe for original GT3 US 1.10.

No guest allocation, memory writes, hook installation, or protocol activation.
A snapshot is NOT proof of a coherent EE frame or a safe adapter lifetime.
"""
import argparse
from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import time

EXPECTED_IDENTITY = ('pbpx-95503', '8aa991b0', '1.10')
# These original-code words are from the checked US 1.10 research profile.
# Keep them outside mutable runtime profiles until independently qualified.
SIGNATURES = (
    (0x00100008, 0x3C020035), (0x00100048, 0x248479F0),
    (0x0026E5D0, 0x2453B140), (0x0026E648, 0x0C09BC18),
    (0x0026E9FC, 0x240A03E0), (0x0026EA00, 0x0C0A22DA),
    (0x0022D050, 0x2484F140), (0x0022D054, 0x24A5ED40),
    (0x0022D058, 0x2406007C), (0x0022D05C, 0x0C09BA4E),
    (0x0022D144, 0x24449910), (0x0022D148, 0x2463ED40),
    (0x0022D158, 0x246503E0), (0x0022D200, 0x24439CF0),
)
# The names and offsets are research annotations, not validated lifecycle IDs.
WATCHES = (
    ('session_state', 0x00352CB4),
    ('driver_pointer', 0x00352CB8),
    ('sequence', 0x00352CC0),
    ('node_count', 0x004AB238),
    ('node_mask', 0x004AB23C),
)


class ProbeRejected(RuntimeError):
    """Unsupported identity, changed snapshot or inconclusive memory."""


@dataclass(frozen=True)
class Snapshot:
    identity: tuple
    fields: dict
    unstable_fields: dict = field(default_factory=dict)
    lifecycle: str = 'unclassified'
    installation_allowed: bool = False


def _identity(pine):
    identity, status = pine.info()
    if identity != EXPECTED_IDENTITY or status != 0:
        raise ProbeRejected('unsupported GT3 identity/revision or VM not running')
    return identity


def _read_u32(pine, address):
    value = pine.read(address)
    if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
        raise ProbeRejected('non-u32 PINE memory response')
    return value


def snapshot(pine, *, allow_changing=False):
    """Reject unknown revisions and torn watch samples; never write EE memory.

    PINE does not expose an atomic guest-frame snapshot. Even matching reads
    before/after do not prove that a value never changed between samples.
    """
    identity = _identity(pine)
    for address, expected in SIGNATURES:
        if _read_u32(pine, address) != expected:
            raise ProbeRejected(f'original GT3 signature mismatch at 0x{address:08x}')
    before = tuple(_read_u32(pine, address) for _, address in WATCHES)
    after = tuple(_read_u32(pine, address) for _, address in WATCHES)
    changes = {name: (a, b) for (name, _), a, b in zip(WATCHES, before, after) if a != b}
    if changes and not allow_changing:
        raise ProbeRejected('changing GT3 watch values; snapshot ambiguous')
    if _identity(pine) != identity:
        raise ProbeRejected('PINE identity changed during probe')
    # Recheck the first executable anchor after the watch sample. No claim of
    # atomicity or a live-code guarantee, especially during VM reset.
    first_addr, first_word = SIGNATURES[0]
    if _read_u32(pine, first_addr) != first_word:
        raise ProbeRejected('GT3 code changed during probe')
    return Snapshot(identity, dict(zip((name for name, _ in WATCHES), after)), changes)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sockets', nargs='+', help='distinct local PCSX2 PINE endpoints')
    parser.add_argument('--samples', type=int, default=1, help='1..100 bounded observations')
    parser.add_argument('--interval', type=float, default=0.25, help='seconds between samples')
    args = parser.parse_args(argv)
    if (len(args.sockets) > 8 or len(set(args.sockets)) != len(args.sockets)
            or not 1 <= args.samples <= 100 or not 0.05 <= args.interval <= 60):
        parser.error('use 1..8 distinct endpoints, 1..100 samples, interval 0.05..60')
    # This research tool accepts only local Unix-domain sockets, never TCP.
    paths = [Path(p).resolve() for p in args.sockets]
    if any(not p.is_socket() for p in paths):
        parser.error('each endpoint must be an existing local Unix PINE socket')
    from pine_sol import Pine
    clients = [Pine(str(p)) for p in paths]
    try:
        for step in range(args.samples):
            for path, client in zip(paths, clients):
                try:
                    observation = asdict(snapshot(client, allow_changing=True))
                    print(json.dumps({'endpoint': str(path), 'sample': step, **observation}), flush=True)
                except (OSError, EOFError, RuntimeError, ValueError) as exc:
                    print(json.dumps({'endpoint': str(path), 'sample': step,
                                      'rejected': str(exc), 'installation_allowed': False}), flush=True)
                    return 2
            if step + 1 < args.samples:
                time.sleep(args.interval)
    finally:
        for client in clients:
            client.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
