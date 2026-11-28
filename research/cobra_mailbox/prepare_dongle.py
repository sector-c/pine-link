"""Offline research-only copy of a verified local Cobra dongle.

Requires CTA Research's executable-recovery/dongle_inventory.py locally.
Never distribute the resulting modified dongle. Both emulators must be stopped.
"""
import argparse
import hashlib
import sys
from pathlib import Path

from cobra_sram import write_copy

ORIGINAL = {
    'jp': ('5c957b24ee2571c324357121baf0f5be9df64948af5d335b24a749f55fbb7397',
           '1ff83980f604e51e3ededc036f7006bc17c60a3a6c2da18b5cc438e75af04e39', 0x25d9f0,
           '6196b6c754a79536ea3cd0aa5f6d08e74f0d35784f8ee2233720e96ff5d679e2',
           'aa0baed9a1e0b3d8c86c13028b04b5c7ddaead0fb202a2b4bcef4f3b94aed168'),
    'ex': ('aaaca41a454d0c4bab862c57feae19e41bb72db5df8ec02554ddfc24a3f5fd8f',
           '61876aaebfd02ad8793ac9b887ee01432d91e8f47c896d5e50e8678fa8f34e89', 0x25d870,
           '6f5161d8fceb524fe4efaa1df3256bc728982d0724d24233a16146321615d09a',
           '016bf29bdb97355e2e11823cc288ec239097b4f2516806f91a3acc91fc9412f4'),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def ecc(buf):
    if len(buf) != 128:
        raise ValueError('ECC block must be 128 bytes')
    c, l0, l1 = 0x77, 0x7f, 0x7f
    for i, b in enumerate(buf):
        for bit in range(8):
            if b >> bit & 1:
                c ^= 7 + 15 * bit
        if b.bit_count() & 1:
            l0 ^= (~i) & 0x7f
            l1 ^= i
    return bytes([c, l0, l1])


def prepare(source, adapter, output, revision, Card):
    card_hash, elf_hash, addr, original_hash, adapter_hash = ORIGINAL[revision]
    old = source.read_bytes()
    data = adapter.read_bytes()
    if digest(old) != card_hash or len(data) != 288 or digest(data) != adapter_hash:
        raise ValueError('wrong original dongle or experimental adapter')
    card = Card(source)
    info, elf = card.files()['CBRLOAD']
    off = addr - 0xfff00
    if digest(elf) != elf_hash or digest(elf[off:off+len(data)]) != original_hash:
        raise ValueError('original ELF or scheduler mismatch')
    chain = []
    c = info['cluster']
    while c != 0xffffffff:
        if c in chain or c < 0:
            raise ValueError('invalid FAT chain')
        chain.append(c)
        nxt = card.fat(c)
        c = nxt if nxt == 0xffffffff else nxt & 0x7fffffff
    raw = bytearray(old)
    changed = set()
    for i, v in enumerate(data, off):
        ix, j = divmod(i, 1024)
        page, within = divmod((card.alloc + chain[ix]) * 1024 + j, 512)
        raw[page * 528 + within] = v
        changed.add(page)
    for page in changed:
        p = page * 528
        for k in range(4):
            a, b = p + k * 128, p + 512 + k * 3
            if old[b:b+3] != ecc(old[a:a+128]):
                raise ValueError('original page ECC mismatch')
            raw[b:b+3] = ecc(raw[a:a+128])
    if source.read_bytes() != old:
        raise RuntimeError('source changed during preparation')
    write_copy(output, raw)
    if Card(output).files()['CBRLOAD'][1] != elf[:off] + data + elf[off+len(data):]:
        raise RuntimeError('output extraction failed; discard output')
    return digest(raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', choices=ORIGINAL, required=True)
    parser.add_argument('--inventory-dir', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--adapter', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.inventory_dir.resolve()))
    from dongle_inventory import Card
    print('experimental copy SHA-256:', prepare(args.source, args.adapter, args.output, args.revision, Card))


if __name__ == '__main__':
    main()
