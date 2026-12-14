"""Build the shared LIBNET handoff shim and fast path for one game table.

Requires clang with MIPS support (llvm-objcopy and llvm-nm are not needed:
the .text section and symbols are read from the object directly). The
committed .hex files next to each game's host code are the artifacts the
hosts load and pin by hash; tests check that this build reproduces them.

    python -m research.libnet.build tc4 nonblocking      # prints hex
    python -m research.libnet.build --check              # rebuild every pinned image
"""
import argparse
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).parent
HANDOFF = HERE/'libnet_handoff.S'
FAST_PATH = HERE/'libnet_fast_path.S'
CLANG = ['-target', 'mipsel-linux-gnu', '-march=mips3', '-mabi=32', '-mno-abicalls', '-fno-pic']
COMPLETIONS = {'poll': 0, 'blocking': 1, 'nonblocking': 2}
FOOTPRINT = 624  # every supported libnet RPC routine is this long; the shim must fit


def games():
    return sorted(p.stem for p in (HERE/'games').glob('*.h'))


def table(game):
    path = HERE/'games'/f'{game}.h'
    if game not in games():
        raise ValueError(f'no LIBNET table for {game!r} (have: {", ".join(games())})')
    return path


def _text_and_symbols(obj):
    b = obj.read_bytes()
    if b[:7] != b'\x7fELF\x01\x01\x01' or struct.unpack_from('<H', b, 18)[0] != 8:
        raise ValueError('not a little-endian MIPS ELF object')
    shoff = struct.unpack_from('<I', b, 32)[0]
    entsize, n, strings = struct.unpack_from('<3H', b, 46)
    if entsize != 40 or not 0 < strings < n or shoff+entsize*n > len(b):
        raise ValueError('bad sections')
    sections = [struct.unpack_from('<10I', b, shoff+40*i) for i in range(n)]
    st = sections[strings]; names = b[st[4]:st[4]+st[5]]
    name = lambda sec: names[sec[0]:].split(b'\0', 1)[0]
    text = [i for i, s in enumerate(sections) if name(s) == b'.text']
    if len(text) != 1:
        raise ValueError('expected one .text section')
    for sec in sections:
        if sec[1] in (4, 9) and sec[5]:
            raise ValueError('shim contains unresolved relocation')
    code = b[sections[text[0]][4]:sections[text[0]][4]+sections[text[0]][5]]
    symbols = {}
    for sec in sections:
        if sec[1] == 2:  # SHT_SYMTAB
            strtab = sections[sec[6]]
            for off in range(sec[4], sec[4]+sec[5], 16):
                st_name, value, _size, _info, _other, shndx = struct.unpack_from('<IIIBBH', b, off)
                if st_name and shndx == text[0]:
                    symbols[b[strtab[4]+st_name:].split(b'\0', 1)[0].decode()] = value
    return code, symbols


def _assemble(source, game, defines, clang):
    with tempfile.TemporaryDirectory() as td:
        obj = Path(td)/'out.o'
        subprocess.run([clang, *CLANG, '-include', str(table(game)), *[f'-D{d}' for d in defines],
                        '-c', str(source), '-o', str(obj)], check=True)
        return _text_and_symbols(obj)


def handoff(game, completion, clang='clang'):
    """(code bytes, {label: offset}) for one game and completion mode."""
    if completion not in COMPLETIONS:
        raise ValueError(f'completion must be one of {", ".join(COMPLETIONS)}')
    code, symbols = _assemble(HANDOFF, game, [f'LN_COMPLETION={COMPLETIONS[completion]}'], clang)
    if not 0 < len(code) <= FOOTPRINT or len(code) % 4:
        raise ValueError('shim size')
    return code, symbols


def fast_path(game, clang='clang'):
    """Fast-path code for the game's non-blocking build."""
    _, symbols = handoff(game, 'nonblocking', clang)
    code, _ = _assemble(FAST_PATH, game, [f'UNLOCK_OFF={symbols["unlock"]-symbols["resume"]}'], clang)
    return code


# The images each host loads, pinned by hash there. (game, build) -> .hex path.
RESEARCH = HERE.parent
PINNED = {
    ('cobra_ex', 'poll'): RESEARCH/'cobra_handoff_retained_ex.hex',
    ('cobra_jp', 'poll'): RESEARCH/'cobra_handoff_retained_jp.hex',
    ('cobra_ex', 'blocking'): RESEARCH/'cobra_handoff_blocking_ex.hex',
    ('cobra_jp', 'blocking'): RESEARCH/'cobra_handoff_blocking_jp.hex',
    ('cobra_ex', 'nonblocking'): RESEARCH/'cobra_handoff_nonblocking_ex.hex',
    ('cobra_jp', 'nonblocking'): RESEARCH/'cobra_handoff_nonblocking_jp.hex',
    ('cobra_ex', 'fast_path'): RESEARCH/'cobra_fast_path_ex.hex',
    ('cobra_jp', 'fast_path'): RESEARCH/'cobra_fast_path_jp.hex',
    ('tc4', 'poll'): RESEARCH/'tc4'/'rpc_handoff.hex',
    ('tc4', 'nonblocking'): RESEARCH/'tc4'/'rpc_handoff_nonblocking.hex',
    ('tc4', 'fast_path'): RESEARCH/'tc4'/'rpc_fast_path.hex',
    ('t5dr_ted1', 'blocking'): RESEARCH/'t5dr'/'handoff_ted1_blocking.hex',
    ('t5dr_ted1', 'poll'): RESEARCH/'t5dr'/'handoff_ted1_poll.hex',
    ('t5dr_tedl', 'blocking'): RESEARCH/'t5dr'/'handoff_tedl_blocking.hex',
    ('t5dr_tedl', 'poll'): RESEARCH/'t5dr'/'handoff_tedl_poll.hex',
}


def build(game, kind, clang='clang'):
    return fast_path(game, clang) if kind == 'fast_path' else handoff(game, kind, clang)[0]


def check(clang='clang'):
    """Names of pinned images this build does not reproduce (empty: all match)."""
    return [f'{g} {k}' for (g, k), path in PINNED.items()
            if build(g, k, clang).hex() != path.read_text(encoding='ascii').strip()]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('game', nargs='?', choices=games())
    ap.add_argument('build', nargs='?', choices=[*COMPLETIONS, 'fast_path'])
    ap.add_argument('--check', action='store_true', help='rebuild every pinned image and compare')
    ap.add_argument('--clang', default='clang')
    args = ap.parse_args(argv)
    if args.check:
        bad = check(args.clang)
        print('\n'.join(f'MISMATCH {b}' for b in bad) or f'all {len(PINNED)} pinned images reproduced')
        return 1 if bad else 0
    if not (args.game and args.build):
        ap.error('give a game and a build, or --check')
    print(build(args.game, args.build, args.clang).hex())
    return 0


if __name__ == '__main__':
    sys.exit(main())
