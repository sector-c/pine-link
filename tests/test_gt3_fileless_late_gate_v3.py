"""Actual four-span v3 guest gate emitted bytes and original CORE admission.

Checks the malloc-call ABI repair, rather than the superseded experimental
v3 layout. This offline test does not prove general PCSX2 JIT invalidation.
"""
import os
from pathlib import Path
import struct
import unittest

from research.gt3.fileless_late_gate_v3 import (
    compile_gate, admission, READY_GATE, READY_POINTER, ALLOC_RETURN,
    BOOTLESS_HEAD, BOOTLESS_BODY, DISPATCH, RUN_ILINK, POINTER, jump)


class GateV3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gate = compile_gate()
        source = os.environ.get('GT3_ORIGINAL_CORE_DECODED')
        cls.original = Path(source).read_bytes() if source else None

    def test_exact_original_core_admission(self):
        if self.original is None:
            self.skipTest('private original decoded CORE unavailable')
        self.assertTrue(admission(self.original))
        self.assertEqual(struct.unpack_from('<I', self.original, 0x1152c8-0x100000)[0], 0x8f8595d4)
        self.assertEqual(struct.unpack_from('<I', self.original, 0x1152cc-0x100000)[0], 0x0c0453f0)
        self.assertEqual(struct.unpack_from('<I', self.original, 0x1152d0-0x100000)[0], 0x0200202d)

    def test_four_original_padding_spans_and_digests(self):
        self.assertEqual([(addr, len(code)) for addr, code in self.gate['spans']],
                         [(BOOTLESS_HEAD, 28), (BOOTLESS_BODY, 32),
                          (ALLOC_RETURN, 24), (READY_GATE, 40)])
        self.assertEqual(self.gate['sha256'], (
            '4ccc5039e41cb3b4cf7a348e09cfe83ab6a6a28c6aa57c749616b517256bbac5',
            '5535af32a9c7992f4191868288e1316c54a0314f65a6fda6ae30b9557264f428',
            '8ec5fc74bb2d96cbdce967c9cdc73fcfcd6b6de6da6aadc8cbeb9befe4a5151b',
            'dac66743363bd3d79e80eeeca5783fe105f1676965a32efc91697672a65d002e'))
        self.assertFalse(self.gate['production_ready'])

    def test_native_result_is_distinct_from_armed_installer(self):
        head = struct.unpack('<7I', self.gate['spans'][0][1])
        ready = struct.unpack('<10I', self.gate['spans'][3][1])
        self.assertEqual(head[6], 0)
        self.assertEqual(ready[9], 0)
        self.assertEqual(head[4], jump(2, BOOTLESS_HEAD+16, READY_GATE))
        self.assertEqual(ready[5], 0x01000008)  # jr t0 to validated installer
        self.assertEqual(ready[6], 0x02002025)  # move a0,s0
        self.assertEqual(self.gate['ready_pointer_address'], READY_POINTER)
        self.assertNotEqual(POINTER, READY_POINTER)

    def test_memalign_restores_stack_a1_and_ra_before_stock(self):
        body = struct.unpack('<8I', self.gate['spans'][1][1])
        tail = struct.unpack('<6I', self.gate['spans'][2][1])
        self.assertEqual(body, (
            0x27bdfff0, 0xffa50000,
            jump(3, BOOTLESS_BODY+8, 0x0026c428), 0x34058000,
            0xdfa50000, 0x27bd0010,
            jump(2, BOOTLESS_BODY+24, ALLOC_RETURN), 0))
        self.assertEqual(tail, (
            0x3c080028, 0xad02583c,
            0x3c1f0011, 0x37ff52d4,
            jump(2, ALLOC_RETURN+16, RUN_ILINK), 0x02002025))
        self.assertTrue(self.gate['guest_a1_preserved_across_allocator'])

    def test_unarmed_ready_also_falls_back_to_original_run_ilink(self):
        ready = struct.unpack('<10I', self.gate['spans'][3][1])
        self.assertEqual(ready[7], jump(2, READY_GATE+28, RUN_ILINK))
        self.assertEqual(ready[8], 0x02002025)
        self.assertEqual(self.gate['dispatch_address'], DISPATCH)
        self.assertEqual(self.gate['dispatch_jal'], jump(3, DISPATCH, BOOTLESS_HEAD))

    def test_original_core_cave_mutation_fails_closed(self):
        if self.original is None:
            self.skipTest('private original decoded CORE unavailable')
        for addr in (BOOTLESS_HEAD, BOOTLESS_BODY, READY_GATE, ALLOC_RETURN):
            with self.subTest(address=hex(addr)):
                data = bytearray(self.original)
                data[addr-0x100000] ^= 1
                with self.assertRaises(ValueError):
                    admission(bytes(data))


if __name__ == '__main__':
    unittest.main()
