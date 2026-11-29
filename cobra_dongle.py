"""Read only the known Cobra checksum data from a local PS2-format dongle.

Geometry and FAT layout: https://www.ps2savetools.com/ps2memcardformat.html
No image is modified, no executable is written or executed, and no game bytes
are distributed. Only the exact previously verified ELF hashes are accepted.
"""
import hashlib
import struct

from cobra_sram import ELFS, load_table

MAGIC = b'Sony PS2 Memory Card Format '
END = 0xffffffff
MAX_CARD_BYTES = 64 * 1024 * 1024


def _u32(data, offset):
    return struct.unpack_from('<I', data, offset)[0]


def _cbrload(card):
    if len(card) < 512 or len(card) > MAX_CARD_BYTES or not card.startswith(MAGIC):
        raise ValueError('unsupported Cobra dongle format')
    page, per_cluster = struct.unpack_from('<HH', card, 0x28)
    count, alloc, limit, root = struct.unpack_from('<IIII', card, 0x30)
    if ((page, per_cluster) != (512, 2) or not 0 < alloc < count or
            not 0 < limit <= count - alloc or root != 0):
        raise ValueError('invalid Cobra dongle geometry')
    if len(card) == count * 1024:
        stride = 512
    elif len(card) == count * 1056:
        stride = 528
    else:
        raise ValueError('Cobra dongle size does not match geometry')

    def cluster(index):
        if not 0 <= index < count:
            raise ValueError('Cobra dongle cluster out of range')
        start = index * 2 * stride
        return card[start:start+512] + card[start+stride:start+stride+512]

    def fat(index):
        indirect, entry = divmod(index, 256)
        super_index, indirect_index = divmod(indirect, 256)
        if super_index >= 32:
            raise ValueError('Cobra dongle FAT out of range')
        indirect_cluster = _u32(card, 0x50 + 4 * super_index)
        if not 0 < indirect_cluster < alloc:
            raise ValueError('invalid Cobra indirect FAT')
        fat_cluster = _u32(cluster(indirect_cluster), 4 * indirect_index)
        if not 0 < fat_cluster < alloc or fat_cluster == indirect_cluster:
            raise ValueError('invalid Cobra FAT cluster')
        return _u32(cluster(fat_cluster), 4 * entry)

    used = set()

    def read_chain(first, length):
        if not 0 < length <= limit * 1024:
            raise ValueError('invalid Cobra dongle file size')
        index, chunks = first, []
        for _ in range((length + 1023) // 1024):
            if not 0 <= index < limit or index in used:
                raise ValueError('Cobra dongle invalid or overlapping FAT chain')
            used.add(index)
            chunks.append(cluster(alloc + index))
            nxt = fat(index)
            if nxt == END:
                if len(chunks) != (length + 1023) // 1024:
                    raise ValueError('Cobra dongle truncated FAT chain')
                return b''.join(chunks)[:length]
            if not nxt & 0x80000000:
                raise ValueError('Cobra dongle unallocated FAT chain')
            index = nxt & 0x7fffffff
        raise ValueError('Cobra dongle FAT chain exceeds declared size')

    # The original Cobra cards store CBRLOAD in the root directory.
    first = cluster(alloc)
    entries = _u32(first, 4)
    if (first[0x40:0x42] != b'.\0' or not 2 <= entries <= limit * 2):
        raise ValueError('invalid Cobra dongle root directory')
    directory = read_chain(root, entries * 512)
    matches = []
    for offset in range(1024, len(directory), 512):
        entry = directory[offset:offset+512]
        mode = struct.unpack_from('<H', entry)[0]
        if entry[0x40:0x60].split(b'\0', 1)[0] != b'CBRLOAD' or not mode & 0x8000:
            continue
        if mode & 0x30 != 0x10:
            raise ValueError('CBRLOAD is not a regular dongle file')
        matches.append((_u32(entry, 0x10), _u32(entry, 4)))
    if len(matches) != 1:
        raise ValueError('expected exactly one original CBRLOAD in Cobra dongle')
    return read_chain(*matches[0])


def dongle_table(card, expected='auto'):
    """Return (revision, checksum table), validated against original hashes."""
    if expected not in ('auto', *ELFS):
        raise ValueError('unsupported Cobra revision')
    elf = _cbrload(card)
    digest = hashlib.sha256(elf).hexdigest()
    revision = next((r for r, (h, _) in ELFS.items() if h == digest), None)
    if revision is None:
        raise ValueError('unrecognized Cobra dongle executable')
    if expected != 'auto' and revision != expected:
        raise ValueError('Cobra dongle revision differs from expected revision')
    return revision, load_table(elf, revision)
