"""Offline CORE cave admission and compiled gate branch protection tests."""
import hashlib
import os
from pathlib import Path
import struct
import unittest
from research.gt3.fileless_late_gate_v2 import (
    READY_GATE,READY_POINTER,BOOTLESS_HEAD,BOOTLESS_BODY,POINTER,
    DISPATCH,compile_gate,admission)
from research.gt3.late_native_allocator_gate import jump


class FilelessGateV2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        original=os.environ.get('GT3_ORIGINAL_CORE_DECODED')
        cls.original=Path(original).read_bytes() if original and Path(original).is_file() else None
        cls.data=compile_gate()

    def test_three_cave_original_core_admission(self):
        if self.original is None:self.skipTest('original private CORE not mounted')
        self.assertTrue(admission(self.original))
        bad=bytearray(self.original);bad[READY_GATE-0x100000+12]=1
        with self.assertRaises(ValueError):admission(bytes(bad))

    def test_gate_pointer_and_ready_are_distinct(self):
        self.assertNotEqual(POINTER,READY_POINTER)
        self.assertEqual([len(b) for a,b in self.data['spans']],[28,32,40])
        self.assertEqual(self.data['ready_pointer_address'],READY_GATE+36)
        self.assertEqual(self.data['native_pointer_address'],BOOTLESS_HEAD+24)

    def test_exact_original_menu_jal_and_delay_retained(self):
        self.assertEqual(self.data['dispatch_jal'],jump(3,DISPATCH,BOOTLESS_HEAD))
        self.assertEqual(self.data['dispatch_original'],0x0c0453f0)

    def test_guest_ready_requires_allocated_pointer_plus_installer_offset(self):
        addr,code=self.data['spans'][2]
        w=struct.unpack('<10I',code)
        self.assertEqual(addr,READY_GATE)
        self.assertEqual(w[2],0x27390700) # addiu t9,t9,0x700
        self.assertEqual(w[3]>>26,5) # bne ready, expected, fallback
        self.assertEqual(w[5],0x01000008) # jr t0
        self.assertEqual(w[6],0x02002025) # move a0,s0
        self.assertEqual(w[9],0) # READY unarmed before host verifies

    def test_original_allocator_result_never_a_jump_target(self):
        head=struct.unpack('<7I',self.data['spans'][0][1]);body=struct.unpack('<8I',self.data['spans'][1][1])
        self.assertEqual(head[2]>>26,4) # branch to malloc if pointer==0
        self.assertEqual(head[4],jump(2,BOOTLESS_HEAD+16,READY_GATE))
        self.assertEqual(head[6],0)
        self.assertEqual(body[0],jump(3,BOOTLESS_BODY,0x0026c428))
        self.assertEqual(body[6],jump(2,BOOTLESS_BODY+24,0x00114fc0))

if __name__=='__main__':unittest.main()
