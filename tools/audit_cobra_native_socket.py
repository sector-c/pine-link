"""Read-only static Cobra/TC4 LIBNET compatibility audit of local original ELFs.

No PINE, guest writes, executable patching, or installation authorization.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

HASHES = (
    'eae3aed7d74462857b7fe0338beed93979a47aa6d5f4dafa4f9c4ef4096d415c',
    '61876aaebfd02ad8793ac9b887ee01432d91e8f47c896d5e50e8678fa8f34e89',
    '1ff83980f604e51e3ededc036f7006bc17c60a3a6c2da18b5cc438e75af04e39',
)
WINDOWS = (
    ('event', 30, 0x2d9d50, 0x25b1c8, 0x25b348),
    ('interface', 42, 0x2d9368, 0x25a7e0, 0x25a960),
    ('address_to_name', 38, 0x2d8c20, 0x25a098, 0x25a218),
    ('name_to_address', 47, 0x2d8b60, 0x259fd8, 0x25a158),
    ('create', 28, 0x2d8d80, 0x25a1f8, 0x25a378),
    ('open', 18, 0x2d8df0, 0x25a268, 0x25a3e8),
    ('close', 18, 0x2d8e38, 0x25a2b0, 0x25a430),
    ('send', 57, 0x2d9108, 0x25a580, 0x25a700),
    ('receive', 68, 0x2d8f48, 0x25a3c0, 0x25a540),
)
MODULES = ('AN986', 'NETCNF', 'NETCNFIF', 'INETCTL', 'MSIFRPC', 'LIBNET', 'INET')


def require(ok, message):
    if not ok:
        raise ValueError(message)


class OriginalElf:
    def __init__(self, path, digest):
        self.raw = path.read_bytes()
        require(hashlib.sha256(self.raw).hexdigest() == digest, 'unknown original ELF: ' + str(path))
        require(self.raw[:6] == b'\x7fELF\x01\x01', 'expected ELF32 little endian')
        phoff = struct.unpack_from('<I', self.raw, 28)[0]
        entsize, count = struct.unpack_from('<HH', self.raw, 42)
        require(entsize == 32 and phoff + entsize * count <= len(self.raw), 'invalid program headers')
        self.segments = []
        for i in range(count):
            kind, off, va, _, size, _, flags, _ = struct.unpack_from('<8I', self.raw, phoff + 32*i)
            if kind == 1 and flags & 1 and size:
                require(off + size <= len(self.raw), 'invalid executable segment')
                self.segments.append((off, va, size))

    def words(self, address, count):
        for off, va, size in self.segments:
            if va <= address and address + count*4 <= va + size:
                return struct.unpack_from('<' + 'I'*count, self.raw, off + address - va)
        raise ValueError('window not in original executable segment')


def normalized(words):
    return tuple(w & 0xfc000000 if w >> 26 in (2, 3) else w for w in words)


def envelope(send, n):
    """Static caller bounds; not permission to publish any RPC response."""
    require(type(send) is bool and type(n) is int and 1 <= n <= (2047 if send else 2048), 'invalid native length')
    align = lambda value: (value + 63) & ~63
    return (align(36+n), 64) if send else (64, align(28+n))


def audit(paths):
    elfs = [OriginalElf(p, h) for p, h in zip(paths, HASHES, strict=True)]
    wrappers = {}
    for name, count, *addresses in WINDOWS:
        rows = [normalized(e.words(a, count)) for e, a in zip(elfs, addresses, strict=True)]
        require(rows[0] == rows[1] == rows[2], 'wrapper mismatch: ' + name)
        wrappers[name] = count
    # Exact static capacity immediates in original TX/RX bind callers.
    for elf, addresses in zip(elfs[1:], ((0x25d3bc, 0x25db14), (0x25d53c, 0x25dc94)), strict=True):
        require(all(elf.words(a, 1) == (0x24050840,) for a in addresses), 'native buffer capacity changed')
    module_matches = {}
    for name in MODULES:
        hashes = [hashlib.sha256((p.parent/name).read_bytes()).hexdigest() for p in paths]
        module_matches[name] = {'cobra_pair_equal': hashes[1] == hashes[2], 'all_equal': len(set(hashes)) == 1}
    return {'scope': 'static only', 'wrappers': wrappers, 'instruction_count': sum(wrappers.values()),
            'module_matches': module_matches, 'native_capacity': 0x840,
            'max_send_envelope': envelope(True, 2047), 'max_receive_envelope': envelope(False, 2048),
            'installation_allowed': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tc4', type=Path)
    parser.add_argument('cobra_ex', type=Path)
    parser.add_argument('cobra_jp', type=Path)
    args = parser.parse_args()
    print(json.dumps(audit((args.tc4, args.cobra_ex, args.cobra_jp)), indent=2))
