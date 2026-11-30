"""Focused failure-injection checks for the stock EE CPU-thread patch grammar."""
import struct
import unittest
from types import SimpleNamespace
from research.gt3.pnach_vsync_stage import PnachRejected, render_vsync_stage


class PatchStageTests(unittest.TestCase):
    def setUp(self):
        base = 0xafc440
        code = struct.pack('<I', 0x3c0c00af) + bytes(2732)
        original = {0x00800000 + i*4: i+2 for i in range(11)}
        updates = {a: v+100 for a, v in original.items()}
        hooks = [(0x00120000 + i*4, 0x11000000+i, 0x22000000+i) for i in range(14)]
        self.plan = SimpleNamespace(allocation=SimpleNamespace(base=base, original=original, replacements=updates), code=code, hooks=hooks)
        self.watches = (0, 9753904, 0, 0, 0)

    def render(self):
        return render_vsync_stage(self.plan, watches=self.watches)

    def state(self, stage):
        ops = self.parse(stage)
        memory = {}
        # First group's D conditions provide the initial original RAM words.
        for op, addr, value in ops:
            if op != 'D':
                break
            phys = addr & 0x0fffffff
            expect = value & 0xffff
            wa = phys & ~3
            memory[wa] = (memory.get(wa, 0) & (0x0000ffff if (phys & 2) else 0xffff0000)) | (expect << (16 if phys & 2 else 0))
        return memory

    @staticmethod
    def parse(stage):
        return [(line.split(',')[2][0].upper(), int(line.split(',')[2], 16), int(line.split(',')[4],16)) for line in stage.text.splitlines()[1:]]

    @staticmethod
    def run_patch(ops, mem):
        i = 0
        while i < len(ops):
            kind, addr, value = ops[i]
            phys = addr & 0x0fffffff
            if kind == 'D':
                expected = value & 0xffff
                current = (mem.get(phys & ~3,0) >> (16 if phys & 2 else 0)) & 0xffff
                if current != expected:
                    i += (value >> 24) + 1
                    continue
            elif kind == '2':
                mem[phys] = value
            else:
                raise AssertionError('unsupported synthetic extended instruction')
            i += 1

    def test_chained_success_and_one_shot(self):
        st = self.render()
        self.assertEqual(st.stage_words,695)
        self.assertEqual(st.precondition_words,44)
        self.assertEqual(st.progress_marker,0xafd43c)
        self.assertEqual(st.guarded_chunks,5)
        self.assertEqual(st.completed_stage,5)
        ops = self.parse(st)
        mem = self.state(st)
        self.run_patch(ops,mem)
        self.assertEqual(mem[st.progress_marker],st.completed_stage)
        self.assertEqual(mem[st.sentinel],st.completed_word)
        self.assertTrue(all(mem.get(a,0)==v for a,v in self.plan.allocation.replacements.items()))
        self.assertEqual(b''.join(struct.pack('<I',mem.get(self.plan.allocation.base+i,0)) for i in range(0,2736,4)),self.plan.code)
        snapshot=dict(mem)
        self.run_patch(ops,mem)
        self.assertEqual(mem,snapshot)

    def test_injected_middle_chunk_rejects_later_commits(self):
        st=self.render()
        ops=self.parse(st)
        marker_d_indices=[i for i,(kind,addr,_) in enumerate(ops) if kind=='D' and (addr&0x0fffffff)==st.progress_marker]
        self.assertEqual(len(marker_d_indices),5)
        idx=marker_d_indices[2]
        kind,addr,value=ops[idx]
        ops[idx]=(kind,addr,(value & ~0xffff)|0xFFFF)
        mem=self.state(st)
        self.run_patch(ops,mem)
        self.assertEqual(mem[st.progress_marker],2)
        self.assertEqual(mem[st.sentinel],0)
        self.assertTrue(all(mem.get(a,0)==v for a,v in self.plan.allocation.original.items()))
        snapshot=dict(mem)
        self.run_patch(ops,mem)
        self.assertEqual(mem,snapshot)

    def test_false_initial_guard_writes_nothing(self):
        st=self.render()
        ops=self.parse(st)
        marker_d_indices=[i for i,(kind,addr,_) in enumerate(ops) if kind=='D' and (addr&0x0fffffff)==st.progress_marker]
        for idx in marker_d_indices:
            kind,addr,value=ops[idx]
            ops[idx]=(kind,addr,(value&~0xffff)|0xffff)
        mem=self.state(st)
        baseline=dict(mem)
        self.run_patch(ops,mem)
        self.assertEqual(mem,baseline)

    def test_reject_wrong_version_and_bad_marker(self):
        with self.assertRaisesRegex(PnachRejected,'unlinked'):
            render_vsync_stage(self.plan,watches=(1,9753904,0,0,0))
        self.plan.code=struct.pack('<I',0x3c0c0000)+bytes(2732)
        with self.assertRaisesRegex(PnachRejected,'marker'):
            self.render()

    def test_reject_overlap_and_inconsistent_original(self):
        a=next(iter(self.plan.allocation.original))
        self.plan.allocation.original[self.plan.allocation.base+0xffc]=self.plan.allocation.original.pop(a)
        self.plan.allocation.replacements[self.plan.allocation.base+0xffc]=self.plan.allocation.replacements.pop(a)
        with self.assertRaisesRegex(PnachRejected,'progress marker'):
            self.render()

    def test_reject_contradictory_original(self):
        addr=self.plan.hooks[0][0]
        self.plan.allocation.original.pop(next(iter(self.plan.allocation.original)))
        self.plan.allocation.original[addr]=42
        self.plan.allocation.replacements.pop(next(iter(self.plan.allocation.replacements)))
        self.plan.allocation.replacements[addr]=142
        with self.assertRaisesRegex(PnachRejected,'contradictory'):
            self.render()

if __name__=='__main__':unittest.main()
