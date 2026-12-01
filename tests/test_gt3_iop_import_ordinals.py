"""Guard the live MIPS-I module against silently binding the wrong IOP kernel API.

Original GT3 USA v1.10 retail PDI1394.IRX and LIBPDI.IRX thbase version 1.01
imports are the authoritative ABI. Modern PS2SDK thbase 1.02 indexes differ:
substituting 0x1f / 0x20 for DelayThread / GetSystemTime caused a live
stock PCSX2 boot to remain black while the original retail 0x21 / 0x22
slots reached the Polyphony Digital startup logo.
"""
from pathlib import Path
import re
import unittest

ASM = Path(__file__).resolve().parents[1] / 'research/gt3/iop_live_probe/imports.S'

# Retail thbase 1.01, NOT modern SDK thbase 1.02.
# Retail PDI1394.IRX: 0x21 DelayThread; retail LIBPDI.IRX: 0x22 GetSystemTime.
THBASE = {'CreateThread': 4, 'StartThread': 6, 'GetThreadId': 20,
          'DelayThread': 33, 'GetSystemTime': 34}
SIFCMD = {'sceSifBindRpc': 15, 'sceSifCallRpc': 16,
          'sceSifRegisterRpc': 17, 'sceSifSetRpcQueue': 19, 'sceSifRpcLoop': 22}
IOMAN = {'open': 4, 'close': 5, 'read': 6, 'write': 7, 'lseek': 8}
LOADCORE = {'RegisterLibraryEntries': 6}


def imports(text):
    sections = re.split(r'^_imp_([a-z][a-z0-9]+):', text, flags=re.M)
    found = {}
    for i in range(1, len(sections), 2):
        lib, content = sections[i:i+2]
        found[lib] = {name: int(ordinal, 16) for name, ordinal in re.findall(
            r'^([A-Za-z]\w*):\s*\n\s*\.word\s+0x03e00008\s*\n\s*\.word\s+0x240000([0-9a-fA-F]{2})',
            content, flags=re.M)}
    return found


class NativeImportSlotTests(unittest.TestCase):
    def test_exports_match_ps2sdk_by_name(self):
        found = imports(ASM.read_text())
        for lib, expected in [('thbase', THBASE), ('sifcmd', SIFCMD),
                              ('ioman', IOMAN), ('loadcore', LOADCORE)]:
            for name, ordinal in expected.items():
                with self.subTest(library=lib, name=name):
                    self.assertEqual(found[lib][name], ordinal)

    def test_retail_thbase_101_ordinals_are_not_modern_102_slots(self):
        found = imports(ASM.read_text())
        self.assertNotEqual(found['thbase']['DelayThread'], 0x1f)
        self.assertNotEqual(found['thbase']['GetSystemTime'], 0x20)


if __name__ == '__main__':
    unittest.main()
