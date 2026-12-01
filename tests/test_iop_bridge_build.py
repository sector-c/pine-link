# SPDX-License-Identifier: GPL-3.0-only
"""Optional MIPS-I compiler check; never writes to PCSX2x6/game memory."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from tools.build_iop_rpc_bridge import build, REQUIRED


@unittest.skipUnless(all(shutil.which(x) for x in ('clang','ld.lld','llvm-objcopy','llvm-objdump')),
                     'offline LLVM MIPS toolchain unavailable')
class MipsBuildTests(unittest.TestCase):
    def test_two_relocations_have_independent_addresses_and_no_imports(self):
        with tempfile.TemporaryDirectory() as temp:
            a=build(Path(temp)/'a',0x100000)
            b=build(Path(temp)/'b',0x140000)
            self.assertFalse(a['live_installation_allowed'])
            self.assertEqual(a['target'],b['target'])
            self.assertEqual(set(a['symbols']),set(REQUIRED))
            self.assertEqual(a['code_data_size'],b['code_data_size'])
            self.assertNotEqual(a['code_sha256'],b['code_sha256'])
            for name in REQUIRED:
                self.assertEqual(int(b['symbols'][name],16)-int(a['symbols'][name],16),0x40000)
            self.assertEqual(json.loads((Path(temp)/'a/manifest.json').read_text()),a)

    def test_unaligned_or_out_of_range_origin_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            for bad in (0,0x1,0x10001,0x300000):
                with self.subTest(addr=hex(bad)),self.assertRaises(ValueError):
                    build(temp,bad)


if __name__=='__main__':unittest.main()
