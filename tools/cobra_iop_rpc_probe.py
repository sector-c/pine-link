"""Read-only Cobra IOP UART RPC locator for stock PCSX2x6 via PiNE.SOL.

Locates resident rw.c IRX and loaded functions by matching unrelocated MIPS
prologues to a live 2 MiB IOP RAM snapshot. Never patches or writes to a guest.
"""
import argparse
import json
import struct

IOP_SIZE = 0x200000
IOP_UNCACHED_KSEG = 0xBC000000
_REQUIRED = ('UartWriteSeq', 'init_uart', 'init_rw', 'tx_rw', 'rx_rw', 'bcc', 'test_th')
_PROLOGUE_LENGTH = 24


def _u16(b, pos):
    return struct.unpack_from('<H', b, pos)[0]


def _u32(b, pos):
    return struct.unpack_from('<I', b, pos)[0]


def _symbol_table(b, start):
    if b[start:start + 4] != b'\x7fELF' or b[start + 4:start + 6] != b'\x01\x01':
        return None
    if _u16(b, start + 16) != 0xFF80 or _u16(b, start + 18) != 8:
        return None  # MIPS IRX, not an arbitrary ELF in IOP RAM
    shoff, shentsize, shnum = _u32(b, start + 32), _u16(b, start + 46), _u16(b, start + 48)
    if shentsize != 40 or not 1 <= shnum <= 64 or shoff > 0x80000:
        return None
    if start + shoff + shnum * 40 > len(b):
        return None
    sections = [struct.unpack_from('<IIIIIIIIII', b, start + shoff + i * 40)
                for i in range(shnum)]
    text_sections = [s for s in sections if s[1] == 1 and s[8] >= 4 and s[5] >= 0x200 and s[3] < 0x10000]
    # Identify .text using executable (SHF_EXECINSTR) bit, not section order.
    text_sections = [s for s in text_sections if s[2] & 0x4]
    if len(text_sections) != 1:
        return None
    section = text_sections[0]
    text_offset, text_len = section[4], section[5]
    if start + text_offset + text_len > len(b):
        return None
    syms = {}
    for s in sections:
        sh_type, soff, ssize, link, entsize = s[1], s[4], s[5], s[6], s[9]
        if sh_type != 2 or entsize != 16 or link >= shnum:
            continue
        if soff > 0x100000 or start + soff + ssize > len(b):
            continue
        strings_sec = sections[link]
        if strings_sec[1] != 3 or start + strings_sec[4] + strings_sec[5] > len(b):
            continue
        strings = b[start + strings_sec[4]:start + strings_sec[4] + strings_sec[5]]
        for rel in range(0, ssize, 16):
            name_offset, value, size, info, other, shidx = struct.unpack_from(
                '<IIIBBH', b, start + soff + rel)
            if name_offset >= len(strings) or (info & 15) != 2:
                continue
            end = strings.find(b'\0', name_offset)
            if end == -1:
                continue
            name = strings[name_offset:end].decode('ascii', errors='replace')
            if name in _REQUIRED and size >= _PROLOGUE_LENGTH and value + _PROLOGUE_LENGTH <= text_len:
                syms[name] = value
        break
    if not all(name in syms for name in _REQUIRED):
        return None
    source_extent = max([shoff + shnum * 40] + [entry[4] + entry[5]
                     for entry in sections if entry[1] != 8 and entry[4] < 0x100000])
    if b'rw.c\x00' not in b[start:start + source_extent]:
        return None
    return text_offset, syms, source_extent


def locate_rw(b):
    """Return unique verified loaded-module location, not write authorization."""
    if len(b) != IOP_SIZE:
        raise ValueError('require exactly 2 MiB IOP RAM; no truncated snapshots')
    images = []
    cursor = 0
    while True:
        start = b.find(b'\x7fELF', cursor)
        if start == -1:
            break
        cursor = start + 4
        if start + 52 > len(b):
            continue
        parsed = _symbol_table(b, start)
        if not parsed:
            continue
        text_off, syms, source_extent = parsed
        target = b[start + text_off + syms['rx_rw']:start + text_off + syms['rx_rw'] + _PROLOGUE_LENGTH]
        choices = []
        scan = 0
        while True:
            location = b.find(target, scan)
            if location == -1:
                break
            scan = location + 4
            base = location - syms['rx_rw']
            if base < 0 or base & 3 or (start <= base < start + source_extent):
                continue  # original unrelocated code in embedded .irx is not the running module
            # test_th has relocated call targets beginning at byte 16.
            # Match its unrelocated 16-byte prologue, all other 24-byte prologues.
            if all(base + sym + (16 if name == 'test_th' else _PROLOGUE_LENGTH) <= len(b) and
                   b[base + sym:base + sym + (16 if name == 'test_th' else _PROLOGUE_LENGTH)] ==
                   b[start + text_off + sym:start + text_off + sym + (16 if name == 'test_th' else _PROLOGUE_LENGTH)]
                   for name, sym in syms.items()):
                choices.append(base)
        for base in sorted(set(choices)):
            images.append({'irx_image_offset': start,
                           'loaded_text_offset': base,
                           'functions': {name: base + syms[name] for name in _REQUIRED}})
    if len(images) != 1:
        raise RuntimeError(f'expected exactly one verified resident Cobra rw.c module; found {len(images)}')
    record = images[0]
    return {'result': 'read-only-resident-rw-module-located',
            'irx_image_iop_offset': f"0x{record['irx_image_offset']:06x}",
            'loaded_text_iop_offset': f"0x{record['loaded_text_offset']:06x}",
            'pine_functions': {name: f"0x{IOP_UNCACHED_KSEG + addr:08x}"
                               for name, addr in record['functions'].items()},
            'iop_functions': {name: f"0x{addr:06x}" for name,addr in record['functions'].items()},
            'installation_allowed': False,
            'reason': 'Identifying code in unmodified emulator does not make hot-patching safe.'}


def read_iop_snapshot(pine):
    """Capture IOP RAM from KSEG1 alias, not virtual 0x1c000000 (often zero)."""
    output = bytearray()
    # Pine.words() rejects >1024 addresses and internally batches 128 words.
    for offset in range(0, IOP_SIZE, 4096):
        addrs = range(IOP_UNCACHED_KSEG + offset, IOP_UNCACHED_KSEG + offset + 4096, 4)
        output.extend(struct.pack('<1024I', *pine.words(addrs)))
    return bytes(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('endpoint', help='Unix PINE socket for already running Cobra PCSX2x6')
    args = parser.parse_args(argv)
    from pine_sol import Pine
    peer = Pine(args.endpoint)
    try:
        identity, status = peer.info()
        if identity[0] != 'nm00021' or status not in (0, 1):
            raise RuntimeError('exact Cobra serial NM00021 running/paused required')
        record = locate_rw(read_iop_snapshot(peer))
        record.update(game=identity[0], vm_status=status)
        print(json.dumps(record, indent=2, sort_keys=True))
        return 0
    except (RuntimeError, ValueError, EOFError, OSError) as exc:
        print(json.dumps({'result': 'unqualified', 'reason': str(exc), 'installation_allowed': False}))
        return 2
    finally:
        peer.close()


if __name__ == '__main__':
    raise SystemExit(main())
