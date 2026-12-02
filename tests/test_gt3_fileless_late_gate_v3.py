"""Original-media and branch-delay checks for fileless ABI-preserving gate.

Original GT3 caller loads a1 from GP-relative memory. The allocator call
must not leak a1=0x8000 into the original runILink function.
"""
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import research.gt3.fileless_late_gate_v3 as gate_module

from research.gt3.fileless_late_gate_v3 import (
    compile_gate, admission, READY_GATE, READY_POINTER, RESUME_GATE,
    BOOTLESS_HEAD, BOOTLESS_BODY, DISPATCH, RUN_ILINK, POINTER, jump)


class GateV3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gate=compile_gate()
        cls.original=Path(os.environ['GT3_ORIGINAL_CORE_DECODED']).read_bytes() if os.environ.get('GT3_ORIGINAL_CORE_DECODED') else None

    def test_exact_original_core_admission(self):
        if self.original is None:self.skipTest('private decoded CORE not present')
        self.assertTrue(admission(self.original))
        self.assertEqual(struct.unpack_from('<I',self.original,0x1152c8-0x100000)[0],0x8f8595d4)
        self.assertEqual(struct.unpack_from('<I',self.original,0x1152cc-0x100000)[0],0x0c0453f0)
        self.assertEqual(struct.unpack_from('<I',self.original,0x1152d0-0x100000)[0],0x0200202d)

    def test_four_verified_aligned_spans(self):
        self.assertEqual([(a,len(code)) for a,code in self.gate['spans']],
            [(BOOTLESS_HEAD,28),(BOOTLESS_BODY,32),(READY_GATE,40),(RESUME_GATE,24)])
        self.assertFalse(self.gate['production_ready'])

    def test_unarmed_native_pointer_is_not_installer_jump(self):
        head=struct.unpack('<7I',self.gate['spans'][0][1]);ready=struct.unpack('<10I',self.gate['spans'][2][1])
        self.assertEqual(head[6],0)
        self.assertEqual(ready[9],0)
        self.assertEqual(head[4],jump(2,BOOTLESS_HEAD+16,READY_GATE))
        self.assertEqual(ready[2],0x27390700)
        self.assertEqual(ready[3]>>26,5)
        self.assertEqual(ready[5],0x01000008)
        self.assertEqual(ready[6],0x02002025)

    def test_malloc_path_restores_arg_gp_and_ra_before_stock(self):
        body=struct.unpack('<8I',self.gate['spans'][1][1])
        resume=struct.unpack('<6I',self.gate['spans'][3][1])
        self.assertEqual(body[0],jump(3,BOOTLESS_BODY,0x0026c428))
        self.assertEqual(body[1],0x34058000)
        self.assertEqual(body[4],jump(2,BOOTLESS_BODY+16,RESUME_GATE))
        self.assertEqual(body[5],0x02002025)
        self.assertEqual(resume[:4],(0x3c1f0011,0x37ff52d4,
                       jump(2,RESUME_GATE+8,RUN_ILINK),0x8f8595d4))

    def test_unarmed_ready_stock_path_uses_same_abi_restorer(self):
        ready=struct.unpack('<10I',self.gate['spans'][2][1])
        self.assertEqual(ready[7],jump(2,READY_GATE+28,RESUME_GATE))
        self.assertEqual(ready[8],0x02002025)
        self.assertEqual(self.gate['ready_pointer_address'],READY_POINTER)
        self.assertNotEqual(POINTER,READY_POINTER)

    def test_unverified_source_is_refused_before_compile(self):
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'changed_gate.S'
            source.write_bytes(gate_module.SOURCE.read_bytes()+b"\n# edited source\n")
            gate_module.compile_gate.cache_clear()
            try:
                with patch.object(gate_module,'SOURCE',source):
                    with self.assertRaisesRegex(ValueError,'verified original CORE gate'):
                        gate_module.compile_gate()
            finally:
                gate_module.compile_gate.cache_clear()
            self.assertEqual(gate_module.compile_gate(),self.gate)

    def test_compiled_gate_reused_for_entire_install_session(self):
        self.assertIs(gate_module.compile_gate(),gate_module.compile_gate())

    def test_original_core_cave_mutation_is_rejected(self):
        if self.original is None:self.skipTest('private decoded CORE not present')
        for addr in (BOOTLESS_HEAD,BOOTLESS_BODY,READY_GATE,RESUME_GATE):
            with self.subTest(addr=hex(addr)):
                b=bytearray(self.original);b[addr-0x100000]^=1
                with self.assertRaises(ValueError):admission(bytes(b))


if __name__=='__main__':unittest.main()
