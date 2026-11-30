"""Specific historical collision and stock boot-ELF regression guards."""
import json
from pathlib import Path
import shutil
import struct
import unittest

from research.gt3.elf_boot_override import (
    CODE_ADDR, DATA_ADDR, ORIGINAL_ENTRY, ORIGINAL_SIZE, PAGE,
    UnsafeOverride, augment_original, build_override,
)
from research.gt3.guest_commit_candidate import build_bootstrap

ROOT = Path(__file__).resolve().parents[1] / 'research' / 'gt3'


def synthetic_original():
    # No Sony/Polyphony data in this test: only the expected MIPS ELF headers.
    data = bytearray(ORIGINAL_SIZE)
    data[:6] = b'\x7fELF\x01\x01'
    struct.pack_into('<HH', data, 16, 2, 8)
    struct.pack_into('<I', data, 24, ORIGINAL_ENTRY)
    struct.pack_into('<I', data, 28, 52)
    struct.pack_into('<HH', data, 42, 32, 1)
    struct.pack_into('<8I', data, 52, 1, 4096, 0x01000000, 0x01000000,
                     269931, 319124, 7, 4096)
    return bytes(data)


class SafeBootResearchTests(unittest.TestCase):
    def test_historical_bootstrap_overwrites_exact_receive_frame_region(self):
        profile = json.loads((ROOT / 'gt3.u.110.protocol').read_text())
        recv, send = (int(profile['memory'][k], 16)
                      for k in ('receive_frames', 'send_frame'))
        self.assertEqual((recv, send - recv), (0x0049ED40, 1024))
        self.assertEqual(recv, 0x0049ED40)
        self.assertNotEqual(recv, CODE_ADDR)
        self.assertNotEqual(recv, DATA_ADDR)

    def test_historical_bootstrap_requires_explicit_disposable_acknowledgement(self):
        with self.assertRaisesRegex(ValueError, 'overlaps GT3 receive frames'):
            build_bootstrap()

    def test_augmented_loader_separates_code_data_and_preserves_original(self):
        original = synthetic_original()
        code = struct.pack('<4I', 0x3c020105, 0x34422000, 0x08040002, 0)
        altered = augment_original(original, code)
        self.assertEqual(struct.unpack_from('<I', altered, 24)[0], CODE_ADDR)
        self.assertEqual(struct.unpack_from('<H', altered, 44)[0], 3)
        self.assertEqual(altered[148:ORIGINAL_SIZE], original[148:])
        self.assertEqual(struct.unpack_from('<8I', altered, 52),
                         struct.unpack_from('<8I', original, 52))
        boot = struct.unpack_from('<8I', altered, 84)
        data = struct.unpack_from('<8I', altered, 116)
        self.assertEqual((boot[2], boot[4:7]), (CODE_ADDR, (PAGE, PAGE, 5)))
        self.assertEqual((data[2], data[4:7]), (DATA_ADDR, (PAGE, PAGE, 6)))
        self.assertEqual(altered[boot[1]:boot[1]+len(code)], code)
        self.assertEqual(altered[data[1]:data[1]+PAGE], bytes(PAGE))

    def test_changed_original_header_not_accepted(self):
        orig = bytearray(synthetic_original())
        orig[84:88] = b'not!'
        with self.assertRaisesRegex(UnsafeOverride, 'spare program-header'):
            augment_original(bytes(orig), bytes(16))

    def test_public_generator_refuses_unrecognized_original(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp) / 'unknown.elf', Path(tmp) / 'generated.elf'
            src.write_bytes(synthetic_original())
            with self.assertRaisesRegex(UnsafeOverride, 'SHA-256 mismatch'):
                build_override(src, out)
            self.assertFalse(out.exists())

    @unittest.skipUnless(shutil.which('clang') and shutil.which('ld.lld'),
                         'MIPS target compiler and LLD required')
    def test_compiled_rendezvous_data_page_is_not_executable(self):
        from research.gt3.elf_boot_override import _extract_code
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            obj, elf = Path(tmp) / 'boot.o', Path(tmp) / 'boot.elf'
            guest = ROOT / 'guest' / 'boot_elf_rendezvous.S'
            subprocess.run(['clang', '-target', 'mipsel-none-elf',
                            '-march=mips3', '-mabi=32', '-mno-abicalls',
                            '-fno-pic', '-c', str(guest), '-o', str(obj)],
                           check=True, capture_output=True)
            subprocess.run(['ld.lld', '-m', 'elf32ltsmip', '-Ttext=0x01050000',
                            '--entry=_start', str(obj), '-o', str(elf)],
                           check=True, capture_output=True)
            code = _extract_code(elf.read_bytes())
        self.assertGreaterEqual(len(code), 64)
        self.assertLess(len(code), PAGE)
        self.assertEqual(code[:4], struct.pack('<I', 0x3c020105))


if __name__ == '__main__':
    unittest.main()
