"""Regression of the proven one-shot PCSX2 VSync pnach syntax only."""
import struct
import unittest
from types import SimpleNamespace

from research.gt3.pnach_vsync_stage import PnachRejected, render_vsync_stage
from research.gt3.observe_stock import WATCHES


class PatchStageTests(unittest.TestCase):
    def setUp(self):
        base = 0xafc440
        code = struct.pack('<I', 0x3c0c00af) + bytes(2732)
        original = {0x00800000 + i*4: i+2 for i in range(11)}
        updates = {a: v+100 for a, v in original.items()}
        hooks = [(0x00120000 + i*4, 0x11000000+i, 0x22000000+i)
                 for i in range(14)]
        self.plan = SimpleNamespace(
            allocation=SimpleNamespace(base=base, original=original, replacements=updates),
            code=code, hooks=hooks)
        self.watches = (0, 9753904, 0, 0, 0)

    def test_conditional_groups_cover_each_exact_write_once(self):
        report = render_vsync_stage(self.plan, watches=self.watches)
        self.assertEqual(report.stage_words, 695)
        self.assertEqual(report.precondition_words, 44)  # synthetic no overlaps
        self.assertEqual(report.sentinel, 0xafc440)
        self.assertEqual(report.completed_word, 0x3c0c00af)
        chunks = report.text.splitlines()[1:]
        data = [line for line in chunks if line.split(',')[2].startswith('2')]
        guards = [line for line in chunks if line.split(',')[2].startswith('D')]
        self.assertEqual(len(data), 695)
        self.assertTrue(guards)
        self.assertEqual(data[-1], 'patch=1,EE,20AFC440,extended,3C0C00AF')
        self.assertEqual(len(data), len(set(line.split(',')[2] for line in data)))
        self.assertTrue(all(0 < int(line.split(',')[4],16) >> 24 <= 255 for line in guards))
        self.assertEqual(report.guarded_chunks, len(guards)//(1+2*report.precondition_words))
        self.assertTrue(all(',extended,' in line for line in chunks))
        self.assertEqual(len(report.text), len(render_vsync_stage(self.plan, watches=self.watches).text))

    def test_reject_stale_state_and_bad_marker(self):
        with self.assertRaisesRegex(PnachRejected, 'unlinked'):
            render_vsync_stage(self.plan, watches=(1, 9753904, 0, 0, 0))
        self.plan.code = struct.pack('<I', 0x3c0c0000) + bytes(2732)
        with self.assertRaisesRegex(PnachRejected, 'marker'):
            render_vsync_stage(self.plan, watches=self.watches)

    def test_reject_overlapping_heap_and_code(self):
        a = next(iter(self.plan.allocation.original))
        self.plan.allocation.original[self.plan.allocation.base] = self.plan.allocation.original.pop(a)
        self.plan.allocation.replacements[self.plan.allocation.base] = self.plan.allocation.replacements.pop(a)
        with self.assertRaises(PnachRejected):
            render_vsync_stage(self.plan, watches=self.watches)

    def test_reject_contradictory_original(self):
        addr = self.plan.hooks[0][0]
        self.plan.allocation.original.pop(next(iter(self.plan.allocation.original)))
        self.plan.allocation.original[addr] = 42
        self.plan.allocation.replacements.pop(next(iter(self.plan.allocation.replacements)))
        self.plan.allocation.replacements[addr] = 142
        with self.assertRaisesRegex(PnachRejected, 'contradictory'):
            render_vsync_stage(self.plan, watches=self.watches)


if __name__ == '__main__':
    unittest.main()
