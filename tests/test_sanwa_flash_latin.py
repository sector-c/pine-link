"""No proprietary ROM data required for these extraction-layout tests."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "tools/recover_sanwa_flash_latin.py"
SPEC = importlib.util.spec_from_file_location("recover_sanwa_flash_latin", SCRIPT)
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


class SanwaFlashLatinTests(unittest.TestCase):
    def test_mapping(self):
        expected = {"0": 0x0590, "9": 0x0599, "A": 0x0981,
                    "M": 0x098D, "Z": 0x099A, "a": 0x0D81,
                    "m": 0x0D8D, "z": 0x0D9A}
        for character, cell in expected.items():
            with self.subTest(character=character):
                self.assertEqual(mod.cell_for_character(character), cell)
        for value in (" ", "!", "MM", ""):
            with self.assertRaises(ValueError):
                mod.cell_for_character(value)

    def test_full_row_mirror_and_padding(self):
        flash = bytearray(mod.CELL_SIZE)
        flash[0] = 0b00000001   # physical x=0 -> display x=23
        flash[2] = 0b10000000   # physical x=23 -> display x=0
        flash[4] = 0b00000010   # physical x=1 -> display x=22
        flash[3] = 255          # physical fourth byte is ignored
        flash[24 * 4] = 255     # lower eight physical rows are ignored
        bmp = mod.decode_cell(bytes(flash), 0)
        self.assertEqual((len(bmp), len(bmp[0])), (24, 24))
        self.assertEqual([i for i, b in enumerate(bmp[0]) if b], [0, 23])
        self.assertEqual([i for i, b in enumerate(bmp[1]) if b], [22])
        self.assertFalse(any(any(row) for row in bmp[2:]))
        self.assertEqual(mod.ink_bounds(bmp), (0, 0, 23, 1))
        self.assertIsNone(mod.ink_bounds([[0] * 24 for _ in range(24)]))
        with self.assertRaises(ValueError):
            mod.decode_cell(bytes(flash), 1)

    def test_reject_unverified_dump(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fake.bin"
            path.write_bytes(b"not a rom")
            with self.assertRaisesRegex(ValueError, "Unrecognized flash dump"):
                mod.read_flash(path)

    def test_pbm_contact_sheet(self):
        fake = bytes(mod.FLASH_SIZE)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "glyphs.pbm"
            mod.save_preview_pbm(fake, path)
            with path.open("rb") as output:
                self.assertEqual(output.readline(), b"P1\n")
                self.assertEqual(output.readline(), b"676 260\n")


if __name__ == "__main__":
    unittest.main()
