"""Opt-in smoke test compiling the actual PCSX2x6 UART source files.

Requires a disposable checkout already patched with the PiNE.LoCo adapter.
This is a production-source translation-unit test, NOT a full PCSX2x6 build.
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='disposable patched PCSX2x6 source directory')
    args = parser.parse_args(argv)
    if sys.platform != 'linux':
        parser.error('real-source UART harness currently requires Linux')
    if not shutil.which('g++'):
        parser.error('requires g++')
    src = args.source.resolve()
    core = src / 'pcsx2' / 'DEV9'
    glue = core / 'ACUART_GLUE.cpp'
    header = core / 'ACUART_LOCO.h'
    try:
        code = glue.read_text()
        if not header.is_file() or 'PINE_LOCO_COBRA_ENDPOINT' not in code or 'NM00021' not in code:
            parser.error('disposable source is not patched for Cobra LoCo')
    except OSError as exc:
        parser.error(str(exc))
    with tempfile.TemporaryDirectory(prefix='pine-loco-real-acuart-') as tmp:
        target = Path(tmp) / 'real_acuart_smoke'
        cmd = ['g++', '-std=c++20', '-O1', '-pthread', '-msse4.1',
               '-ffunction-sections', '-fdata-sections', '-Wl,--gc-sections',
               '-I' + str(src), '-I' + str(src / 'pcsx2'),
               '-I' + str(src / 'common'),
               '-I' + str(src / '3rdparty' / 'fmt' / 'include'),
               str(ROOT / 'emulator' / 'tests' / 'test_real_acuart.cpp'),
               str(core / 'ACUART.cpp'), str(glue), '-o', str(target)]
        subprocess.run(cmd, check=True, timeout=90)
        subprocess.run([str(target)], check=True, timeout=15)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
