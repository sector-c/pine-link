"""Offline, copy-only Cobra cabinet preparation. Never edit mounted SRAM.

The lookup table is read from the user's verified CBRLOAD ELF, not shipped.
This does not determine the language/region of an SRAM image or launch a VM.
"""
import argparse
import hashlib
import os
from pathlib import Path
import struct

SIZE = 0x8000
RECORD_SIZE = 0x1360
RECORDS = (0, RECORD_SIZE)
ROLE_OFFSET = 0x1bc
CHECKSUM_OFFSET = 0x1358
MARKER_OFFSET = 0x1354
MARKER = 0xAA55AA55
ELFS = {
    'ex': ('61876aaebfd02ad8793ac9b887ee01432d91e8f47c896d5e50e8678fa8f34e89', 0x48cc90),
    'jp': ('1ff83980f604e51e3ededc036f7006bc17c60a3a6c2da18b5cc438e75af04e39', 0x48ce90),
}
TABLE_SHA256 = '2c055c798d9cfe7ad23c03b6fca0ae338c623f0708325a79052ce8cf94eb1abc'


def load_table(elf, revision):
    if revision not in ELFS:
        raise ValueError('unsupported Cobra revision')
    digest, offset = ELFS[revision]
    if hashlib.sha256(elf).hexdigest() != digest:
        raise ValueError('CBRLOAD does not match selected revision')
    raw = elf[offset:offset + 512]
    if hashlib.sha256(raw).hexdigest() != TABLE_SHA256:
        raise ValueError('native SRAM lookup table mismatch')
    return struct.unpack('<256H', raw)


def checksum(payload, table):
    if len(payload) != CHECKSUM_OFFSET or len(table) != 256:
        raise ValueError('invalid checksum input')
    value = 0
    for byte in payload:
        value = ((value << 8) ^ table[(value >> 8) ^ byte]) & 0xffff
    return value


def inspect(image, table):
    if len(image) != SIZE:
        raise ValueError('expected 32 KiB Cobra SRAM')
    roles = []
    for base in RECORDS:
        if struct.unpack_from('<I', image, base + MARKER_OFFSET)[0] != MARKER:
            raise ValueError('unexpected SRAM record marker')
        stored = struct.unpack_from('<H', image, base + CHECKSUM_OFFSET)[0]
        if stored != checksum(image[base:base + CHECKSUM_OFFSET], table):
            raise ValueError('invalid SRAM record checksum')
        selector = struct.unpack_from('<I', image, base + ROLE_OFFSET)[0]
        if selector not in (0, 1):
            raise ValueError('unsupported native cabinet selector')
        roles.append(selector + 1)
    if roles[0] != roles[1]:
        raise ValueError('SRAM cabinet records disagree; resolve natively first')
    return roles[0]


def prepare(image, table, pcb):
    if type(pcb) is not int or pcb not in (1, 2):
        raise ValueError('PCB must be 1 or 2')
    inspect(image, table)
    result = bytearray(image)
    for base in RECORDS:
        pos = base + ROLE_OFFSET
        struct.pack_into('<I', result, pos, pcb - 1)
        struct.pack_into('<H', result, base + CHECKSUM_OFFSET,
                         checksum(result[base:base + CHECKSUM_OFFSET], table))
    result = bytes(result)
    if inspect(result, table) != pcb:
        raise RuntimeError('prepared cabinet verification failed')
    return result


def assign_pair(first, second, table):
    """Preserve complementary assignments; keep first on duplicate IDs."""
    a, b = inspect(first, table), inspect(second, table)
    return first, second if a != b else prepare(second, table, 3 - a)


def write_copy(path, image):
    # Exclusive creation prevents clobbering the source, a backup, or an
    # existing emulator profile. The caller must keep both VMs stopped.
    with Path(path).open('xb') as out:
        out.write(image)
        out.flush()
        os.fsync(out.fileno())
    if Path(path).read_bytes() != image:
        raise RuntimeError('output verification failed; discard output')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--revision', required=True, choices=tuple(ELFS))
    p.add_argument('--elf', required=True, type=Path)
    p.add_argument('source', type=Path)
    p.add_argument('--pcb', type=int, choices=(1, 2))
    p.add_argument('--output', type=Path)
    args = p.parse_args(argv)
    if (args.pcb is None) != (args.output is None):
        p.error('--pcb and --output must be supplied together')
    try:
        table = load_table(args.elf.read_bytes(), args.revision)
        original = args.source.read_bytes()
        pcb = inspect(original, table)
        if args.output is not None:
            result = prepare(original, table, args.pcb)
            write_copy(args.output, result)
            print(f'PCB{pcb} -> PCB{args.pcb}; new offline copy: {args.output}')
        else:
            print(f'PCB{pcb}; both SRAM records validated')
    except (OSError, ValueError, RuntimeError) as exc:
        p.exit(1, f'Cobra SRAM rejected: {exc}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
