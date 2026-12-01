"""Review/apply an explicit Cobra ACUARTDevice shim to a disposable PCSX2x6 checkout.

Default is read-only verification. Never run --apply against an original checkout.
Only ACUART_GLUE.cpp and new ACUART_LOCO.h are touched; no game code changed.
"""
import argparse
import hashlib
from pathlib import Path

HEADER = Path(__file__).with_name('ACUART_LOCO.h')
TARGET = Path('pcsx2/DEV9/ACUART_GLUE.cpp')
NEW_HEADER = Path('pcsx2/DEV9/ACUART_LOCO.h')

NEEDLE_INCLUDE = '#include "ACUART_GLUE.h"\n'
NEEDLE_HANDLER = '''    else 
        return false;
    s_device->Reset();'''
ADD_HANDLER = '''    else if (S == "NM00021") {
        // Explicit per-process opt-in: no change to other arcade games.
        const char* endpoint = std::getenv("PINE_LOCO_COBRA_ENDPOINT");
        if (!endpoint || !*endpoint) {
            s_device.reset(); // never retain a stale prior-game UART handler
            return false;
        }
        s_device = std::make_unique<PiNELoCo::ExternalUART>(endpoint);
    }
    else
        return false;
    s_device->Reset();'''


def build_changes(source):
    if (source.count(NEEDLE_INCLUDE) != 1 or source.count(NEEDLE_HANDLER) != 1):
        raise ValueError('Unrecognized ACUART_GLUE.cpp: inspect upstream before adapting')
    if 'NM00021' in source or 'ACUART_LOCO.h' in source:
        raise ValueError('Existing Cobra handler or LoCo hook; refusing overwrite')
    if 'NM00010' not in source or 'NM00001' not in source:
        raise ValueError('Known upstream UART handlers missing')
    source = source.replace(NEEDLE_INCLUDE, NEEDLE_INCLUDE + '#include "ACUART_LOCO.h"\n#include <cstdlib>\n', 1)
    source = source.replace(NEEDLE_HANDLER, ADD_HANDLER, 1)
    return source


def inspect(repo):
    target = repo / TARGET
    header = repo / NEW_HEADER
    if header.exists() or header.is_symlink():
        raise FileExistsError('ACUART_LOCO.h already exists; refusing overwrite')
    if target.is_symlink():
        raise ValueError('ACUART_GLUE.cpp is a symbolic link')
    original = target.read_text()
    modified = build_changes(original)
    return target, header, original, modified


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repo', type=Path, help='disposable PCSX2x6 source tree')
    parser.add_argument('--apply', action='store_true', help='copy shim and edit disposable source')
    parser.add_argument('--confirm-disposable-copy', action='store_true')
    args = parser.parse_args(argv)
    target, dest, original, modified = inspect(args.repo)
    digest = hashlib.sha256(original.encode()).hexdigest()
    print('Upstream ACUART_GLUE.cpp SHA256:', digest)
    print('Prepared independent per-cabinet Cobra UART named pipe / Unix socket adapter.')
    if not args.apply:
        print('Read-only inspection complete; add --apply --confirm-disposable-copy to patch a clone.')
        return 0
    if not args.confirm_disposable_copy:
        parser.error('must explicitly confirm that repo is a disposable emulator checkout')
    backup = target.with_suffix('.cpp.pre-loco.bak')
    if backup.exists() or backup.is_symlink():
        parser.error('existing backup; refusing overwrite')
    backup.write_bytes(original.encode())
    try:
        dest.write_bytes(HEADER.read_bytes())
        target.write_text(modified)
    except BaseException:
        target.write_text(original)
        if dest.exists():
            dest.unlink()
        raise
    print('Applied to disposable copy. Backup:', backup)
    print('Run this emulator with PINE_LOCO_COBRA_ENDPOINT=<private per-cabinet endpoint>.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
