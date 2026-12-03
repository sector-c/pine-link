"""Exercise emitted candidate gate words in a tiny instruction-subset interpreter.

The interpreter is not PCSX2 and makes no instruction-cache/lifetime claim.
"""
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'research/gt3/guest/permanent_gate_candidate.S'
READY = 0x004B3C38
INSTALLER = 0x004B3340
CALLER_RA = 0x001152D4
ORIGINAL = 0x00114FC0
DIGEST = '9790add573e0336a00935959646a14ef71ade3dc54f79191de2d7ba82cae52d6'


def compile_words():
    with tempfile.TemporaryDirectory() as tmp:
        obj, raw = Path(tmp)/'gate.o', Path(tmp)/'gate.bin'
        subprocess.run(['clang','-target','mipsel-none-elf','-march=mips4',
                        '-mabi=32','-mno-abicalls','-fno-pic','-c',str(SOURCE),
                        '-o',str(obj)], check=True)
        subprocess.run(['llvm-objcopy','-O','binary','--only-section=.text',str(obj),str(raw)],check=True)
        return raw.read_bytes()


def execute(data, ready):
    regs = [i*0x123456789 for i in range(32)]
    regs[31] = CALLER_RA
    before = tuple(regs)
    target = None
    for i,(w,) in enumerate(struct.iter_unpack('<I',data)):
        op,rs,rt,rd,fn = w>>26,(w>>21)&31,(w>>16)&31,(w>>11)&31,w&63
        imm = w&0xffff
        signed = imm-65536 if imm&0x8000 else imm
        if target is not None:
            if w or i != len(data)//4-1:
                raise AssertionError('expected exactly one final nop delay slot')
        elif op == 15: regs[rt] = imm<<16
        elif op == 35:
            if regs[rs]+signed != READY: raise AssertionError('unexpected memory access')
            regs[rt] = ready if ready < 0x80000000 else ready-0x100000000
        elif op == 13: regs[rt] = regs[rs]|imm
        elif op == 9: regs[rt] = regs[rs]+signed
        elif op == 0 and fn == 38: regs[rd] = regs[rs]^regs[rt]
        elif op == 0 and fn == 11:
            if regs[rt]: regs[rd] = regs[rs]
        elif op == 0 and fn == 8: target = regs[rs]
        else: raise AssertionError('unexpected instruction')
        regs[0] = 0
    return target, before, tuple(regs)


class PermanentGateCandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.code = compile_words()

    def test_exact_candidate_size_and_digest(self):
        self.assertEqual(len(self.code),32)
        self.assertEqual(hashlib.sha256(self.code).hexdigest(),DIGEST)

    def test_ready_pointer_must_match_exactly(self):
        for ready in (0,1,INSTALLER-4,INSTALLER+4,0xffffffff,0x804b3340,0xdeadbeef,INSTALLER):
            with self.subTest(ready=hex(ready)):
                target,_,_ = execute(self.code,ready)
                self.assertEqual(target,INSTALLER if ready==INSTALLER else ORIGINAL)

    def test_preserves_caller_state_except_three_temporaries(self):
        for ready in (0,INSTALLER):
            _,before,after = execute(self.code,ready)
            for reg in set(range(32))-{8,9,10}:
                self.assertEqual(before[reg],after[reg])


if __name__ == '__main__': unittest.main()
