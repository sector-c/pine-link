"""Offline build equivalence for a research-only, borrowed-buffer GT3 shim.

Does not run PCSX2 or write guest memory. The PINE-only live result is not
permission to enable the unowned scratch buffer in production.
"""
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from research.gt3.late_allocator_relocation import build_relocated_adapter

GUEST=Path(__file__).resolve().parents[1] / 'research/gt3/guest'
SOURCE=GUEST/'fileless_ilink_native_malloc_candidate.S'
LAYOUT=GUEST/'fileless_ilink_native_malloc_candidate.ld'
SHA='288ecc2e7e6b07331754d7e6d9bfc73a41448936931974ec2cd620dbf792f848'


def compile_candidate():
    with tempfile.TemporaryDirectory() as d:
        o, elf, raw=(Path(d)/name for name in ('guest.o','guest.elf','guest.bin'))
        subprocess.run(['clang','-target','mipsel-none-elf','-march=mips3','-mabi=32',
                        '-mno-abicalls','-fno-pic','-c',str(SOURCE),'-o',str(o)],check=True)
        subprocess.run(['ld.lld','-m','elf32ltsmip','-T',str(LAYOUT),str(o),'-o',str(elf)],check=True)
        subprocess.run(['llvm-objcopy','-O','binary','--only-section=.text',str(elf),str(raw)],check=True)
        return raw.read_bytes()


class LateNativeMallocCandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.code=compile_candidate()

    def test_live_byte_for_byte_rebuild(self):
        self.assertEqual(len(self.code),1024)
        self.assertEqual(hashlib.sha256(self.code).hexdigest(),SHA)

    def test_guest_status_pointer_and_guard_magic(self):
        self.assertEqual(struct.unpack_from('<5I',self.code,0x2c0),
                         (0,0,0,0,0x47543341))

    def test_uses_original_native_memalign_and_stock_continuation(self):
        words=struct.unpack('<256I',self.code)
        jal=lambda address: (3<<26)|((address>>2)&0x03ffffff)
        jump=lambda address: (2<<26)|((address>>2)&0x03ffffff)
        self.assertEqual(words.count(jal(0x0026c428)),1)
        self.assertEqual(words.count(jump(0x00114fc0)),1)
        self.assertEqual(words.count(0x24040040),1) # a0=64
        self.assertEqual(words.count(0x34a58000),1) # a1=32768

    def test_no_patch_file_created_by_build(self):
        self.assertFalse(LAYOUT.suffix=='.pnach')
        self.assertEqual(len(list(GUEST.glob('fileless_ilink_*.pnach'))),0)

    def test_new_live_pointer_can_link_dynamic_adapter(self):
        p=build_relocated_adapter(0x01d205c0)
        self.assertEqual(p['adapter_sha256'],
            'cf8ef9c725401391797a56d31c1922a94b0ae87992f71994b70c5b59587547a7')
        self.assertEqual(len(p['hooks']),13)
        self.assertFalse(p['guest_transaction_relocated'])
        self.assertFalse(p['safe_to_install'])


if __name__=='__main__':unittest.main()
