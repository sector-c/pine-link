"""Create an identity-locked, no-op PCSX2 boot-patch *admission probe*.

The emitted optional .pnach does NOT redirect executable control flow. It
writes the exact original word to the exact original GT3 USA v1.10 bootloader
ExecPS2 handoff JAL, solely to test PCSX2 per-game patch discovery and startup order
in a disposable emulator profile. Do not confuse this with a bootstrap.
"""
import argparse
from pathlib import Path

from research.gt3.bootstrap_handoff_audit import audit, image_bytes, word

NAME = 'PBPX-95503_8AA991B0.pnach'
ENTRY = 0x01000650
ORIGINAL = 0x0C405BDC


def build_admission_probe(original_boot):
    image = image_bytes(original_boot)
    report = audit(image)
    if word(image, ENTRY) != ORIGINAL or report['original_execps2_handoff_call'] != f'0x{ENTRY:08x}':
        raise ValueError('original entry JAL no longer matches')
    return ('// Research-only no-op probe: USA v1.10 original GT3 bootloader handoff.\n'
            '// Does not redirect execution or reserve guest memory.\n'
            '// Must never be used as proof of guest bootstrap execution.\n'
            'patch=0,EE,01000650,word,0C405BDC\n')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('original_boot', type=Path)
    p.add_argument('--out-dir', type=Path, help='output directory; never installs into PCSX2 automatically')
    args = p.parse_args(argv)
    try:
        content = build_admission_probe(args.original_boot)
        if args.out_dir is None:
            print(f'Suggested private filename: {NAME}\n{content}', end='')
            return 0
        if not args.out_dir.is_dir() or args.out_dir.is_symlink():
            raise ValueError('out-dir must be a real existing directory')
        out = args.out_dir / NAME
        if out.exists():
            raise ValueError('refusing to overwrite any existing patch file')
        out.write_text(content, encoding='utf8')
        print(out)
        return 0
    except (OSError, ValueError) as exc:
        print(f'rejected: {exc}')
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
