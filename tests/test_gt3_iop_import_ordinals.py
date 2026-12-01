"""Guard the live MIPS-I module against silently binding the wrong IOP kernel API.

Ordinals sourced from PS2SDK iop/system/threadman/src/exports.tab and
iop/system/sifcmd/src/exports.tab. Zero-based export slots, not comments.
"""
from pathlib import Path
import re
import unittest

ASM = Path(__file__).resolve().parents[1] / 'research/gt3/iop_live_probe/imports.S'

# 0x21 is SetAlarm, not DelayThread. 0x22 is iSetAlarm, not GetSystemTime.
THBASE = {'CreateThread': 4, 'StartThread': 6, 'GetThreadId': 20,
          'DelayThread': 31, 'GetSystemTime': 32}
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

    def test_delaythread_cannot_alias_alarm_function(self):
        found = imports(ASM.read_text())
        self.assertNotEqual(found['thbase']['DelayThread'], 0x21)
        self.assertNotEqual(found['thbase']['GetSystemTime'], 0x22)


if __name__ == '__main__':
    unittest.main()
