"""Original CORE and exact 2226-PFIM live gate build, pinned ABI-stack design."""
import hashlib
import os
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import research.gt3.fileless_late_gate_stack_abi as gate

EXPECTED=('4ccc5039e41cb3b4cf7a348e09cfe83ab6a6a28c6aa57c749616b517256bbac5',
          '5535af32a9c7992f4191868288e1316c54a0314f65a6fda6ae30b9557264f428',
          '8ec5fc74bb2d96cbdce967c9cdc73fcfcd6b6de6da6aadc8cbeb9befe4a5151b',
          'dac66743363bd3d79e80eeeca5783fe105f1676965a32efc91697672a65d002e')

class FilelessStackABITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=gate.compile_gate()

    def test_exact_live_rebuild_digests_and_spans(self):
        self.assertEqual(self.data['sha256'],EXPECTED)
        self.assertEqual([(a,len(b)) for a,b in self.data['spans']],
                         [(0x00285824,28),(0x0028e760,32),(0x00308080,24),(0x00308100,40)])

    def test_preserve_original_a1_on_guest_stack(self):
        words=struct.unpack('<8I',self.data['spans'][1][1])
        self.assertEqual(words,(0x27bdfff0,0xffa50000,
            gate.jump(3,gate.BOOTLESS_BODY+8,gate.MEMALIGN),0x34058000,
            0xdfa50000,0x27bd0010,
            gate.jump(2,gate.BOOTLESS_BODY+24,gate.ALLOC_RETURN),0))
        self.assertTrue(self.data['guest_a1_preserved_across_allocator'])

    def test_original_mode_fallback_and_native_ready_distinct(self):
        head=struct.unpack('<7I',self.data['spans'][0][1]);ready=struct.unpack('<10I',self.data['spans'][3][1])
        self.assertEqual(head[-1],0)
        self.assertEqual(ready[-1],0)
        self.assertEqual(head[4],gate.jump(2,gate.BOOTLESS_HEAD+16,gate.READY_GATE))
        self.assertNotEqual(self.data['native_pointer_address'],self.data['ready_pointer_address'])

    def test_original_core_caves_admitted(self):
        path=os.environ.get('GT3_ORIGINAL_CORE_DECODED')
        if not path:self.skipTest('private original decoded CORE not available')
        original=Path(path).read_bytes()
        self.assertTrue(gate.admission(original))
        for address in (0x00285824,0x0028e760,0x00308080,0x00308100):
            with self.subTest(address=hex(address)):
                bad=bytearray(original);bad[address-0x100000]^=1
                with self.assertRaises(ValueError):gate.admission(bytes(bad))

    def test_source_hash_mismatch_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            altered=Path(tmp)/'altered.S'
            altered.write_bytes(gate.SOURCE.read_bytes()+b'\n# changed\n')
            gate.compile_gate.cache_clear()
            try:
                with patch.object(gate,'SOURCE',altered):
                    with self.assertRaisesRegex(ValueError,'verified stack-preserving'):
                        gate.compile_gate()
            finally:
                gate.compile_gate.cache_clear()
            self.assertEqual(gate.compile_gate()['sha256'],EXPECTED)

    def test_cached_code_reuse(self):
        self.assertIs(gate.compile_gate(),gate.compile_gate())

if __name__=='__main__':unittest.main()
