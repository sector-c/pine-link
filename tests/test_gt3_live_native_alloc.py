"""Synthetic-only containment tests; never launches PCSX2 or writes a real guest."""
import struct
import tempfile
from pathlib import Path
import unittest
from research.gt3.live_native_alloc import (CAVE, CAVE_LENGTH, HOOK, ORIGINAL_HOOK,
    PHASE, JUMP, GAME, SIGNATURES, ProbeFailure, WriteGate, load_elf, run)


class Fake:
    def __init__(self):
        self.memory = {**SIGNATURES, 0x003531C8: 0x004B2C10, 0x004A9EC0: 0x004B2C10}
        self.ptr = 0x0098EF00
        self.writes = []
        self.ident = (GAME, 0)
        self.memory.update({CAVE + i: 0 for i in range(0, CAVE_LENGTH, 4)})
        self.memory.update({self.ptr-16: 0x0098EEC0, self.ptr-12: self.ptr+0x8000,
                            self.ptr-8: 0xffffffff, self.ptr-4: 0xffffffff})

    def info(self):
        return self.ident

    def words(self, addrs):
        return tuple(self.memory.get(a, 0) for a in addrs)

    def block(self, address, n):
        return b''.join(struct.pack('<I', self.memory.get(address+i, 0))
                        for i in range(0, n, 4))

    def write_words(self, items):
        for address, val in items:
            self.writes.append((address, val))
            self.memory[address] = val
            if address == HOOK and val == JUMP:
                self.memory[PHASE] = 2
                self.memory[PHASE+4] = self.ptr
            if address == PHASE and val == 7:
                self.memory[PHASE] = 4
                self.memory[PHASE+8] = 0x504c4132
                self.memory[self.ptr-8] = 0
                self.memory[self.ptr-4] = 0


class NativeAllocLiveTests(unittest.TestCase):
    def setUp(self):
        self.fake = Fake()
        raw = bytearray(CAVE_LENGTH)
        struct.pack_into('<I', raw, 0x2d0, 0x47543341)
        self.stage = bytes(raw)

    def test_full_synthetic_round_trip_restores_original(self):
        report = run(self.fake, self.stage, timeout=1, settle_seconds=0,
                     sleep=lambda _: None)
        self.assertEqual([e['step'] for e in report['events']],
                         ['preflight', 'hooked', 'allocated', 'executed_and_freed',
                          'hook_restored', 'stage_restored'])
        self.assertEqual(self.fake.words((HOOK,)), (ORIGINAL_HOOK,))
        self.assertEqual(self.fake.block(CAVE, CAVE_LENGTH), b'\0'*CAVE_LENGTH)
        self.assertGreater(report['total_guest_words_written'], 256)

    def test_disallow_unowned_memory_write(self):
        gate = WriteGate(self.fake)
        for address in (0x100000, 0x26c428, 0x1f00000, CAVE-4, CAVE+0x400):
            with self.subTest(address=address), self.assertRaises(ProbeFailure):
                gate.words([(address, 0)])
        self.assertFalse(self.fake.writes)

    def test_occupied_cave_refused_without_any_write(self):
        self.fake.memory[CAVE+100] = 1
        with self.assertRaisesRegex(ProbeFailure, 'not stable/empty'):
            run(self.fake, self.stage, timeout=1, settle_seconds=0,
                sleep=lambda _: None)
        self.assertFalse(self.fake.writes)

    def test_wrong_guest_refused_without_any_write(self):
        self.fake.ident = (('pbpx-95503', 'ffffffff', '1.10'), 0)
        with self.assertRaises(ProbeFailure):
            run(self.fake, self.stage, timeout=1, settle_seconds=0,
                sleep=lambda _: None)
        self.assertFalse(self.fake.writes)

    def test_occupied_original_hook_refused(self):
        self.fake.memory[HOOK] = JUMP
        with self.assertRaises(ProbeFailure):
            run(self.fake, self.stage, timeout=1, settle_seconds=0,
                sleep=lambda _: None)
        self.assertFalse(self.fake.writes)

    def test_inflight_stage_is_never_erased(self):
        fake = self.fake
        original = fake.write_words
        def halted(items):
            items = list(items)
            original(items)
            if (HOOK, JUMP) in items:
                fake.memory[PHASE] = 9
        fake.write_words = halted
        with self.assertRaisesRegex(ProbeFailure, 'in-flight'):
            run(fake, self.stage, timeout=0, settle_seconds=0,
                sleep=lambda _: None)
        self.assertEqual(fake.words((HOOK,)), (ORIGINAL_HOOK,))
        self.assertEqual(fake.words((PHASE,)), (9,))

    def test_untriggered_hook_does_not_erase_possible_guest_code(self):
        fake = self.fake
        original = fake.write_words
        def no_malloc(items):
            items = list(items)
            original(items)
            if (HOOK, JUMP) in items:
                fake.memory[PHASE] = 0
        fake.write_words = no_malloc
        with self.assertRaisesRegex(ProbeFailure, 'incomplete bootstrap'):
            run(fake, self.stage, timeout=0, settle_seconds=0,
                sleep=lambda _: None)
        self.assertEqual(fake.words((HOOK,)), (ORIGINAL_HOOK,))
        self.assertNotEqual(fake.block(CAVE, CAVE_LENGTH), b'\\0'*CAVE_LENGTH)

    def test_misleading_elf_with_changed_code_rejected(self):
        raw = bytearray(84 + CAVE_LENGTH)
        raw[:6] = bytes((0x7f,)) + b'ELF' + bytes((1, 1))
        struct.pack_into('<HH', raw, 16, 2, 8)
        struct.pack_into('<II', raw, 24, CAVE, 52)
        struct.pack_into('<HH', raw, 42, 32, 1)
        struct.pack_into('<8I', raw, 52, 1, 84, CAVE, CAVE,
                         CAVE_LENGTH, CAVE_LENGTH, 5, 64)
        struct.pack_into('<I', raw, 84, ORIGINAL_HOOK)
        struct.pack_into('<I', raw, 84 + 0x2d0, 0x47543341)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'untrusted.elf'
            path.write_bytes(raw)
            with self.assertRaisesRegex(ProbeFailure, 'unrecognized GT3 bootstrap bytes'):
                load_elf(path)

    def test_invalid_elf_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp)/'probe.elf'
            bad.write_bytes(b'not an elf')
            with self.assertRaisesRegex(ProbeFailure, 'invalid little-endian'):
                load_elf(bad)


if __name__ == '__main__':
    unittest.main()
