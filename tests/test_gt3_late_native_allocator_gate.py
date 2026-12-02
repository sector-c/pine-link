"""Instruction-level dry run of a proposed late GT3 allocator entry.

This deliberately does NOT emulate an R5900, cache, JIT, interrupts or PINE.
"""
import struct
import os
import unittest
from pathlib import Path

from research.gt3.late_native_allocator_gate import (
    BOOTLESS_HEAD, BOOTLESS_BODY, POINTER, DISPATCH, DISPATCH_ORIGINAL,
    DISPATCH_DELAY, MEMALIGN, RUN_ILINK, compile_candidate,
    original_core_admission, references, verify_native_allocation)

HISTORICAL_POINTER = 0x0098EF00


def execute_once(image, memory, *, returned=HISTORICAL_POINTER):
    instruction = {BOOTLESS_HEAD+4*i:w for i,(w,) in
                   enumerate(struct.iter_unpack('<I',image['head'][:24]))}
    instruction.update({BOOTLESS_BODY+4*i:w for i,(w,) in
                        enumerate(struct.iter_unpack('<I',image['body']))})
    regs=[0]*32
    regs[4]=0xDEADC0DE
    regs[16]=0x01234567  # original ArcadeControl::mainLoop s0
    regs[31]=DISPATCH+8  # original JAL + preserved delay slot
    regs[29]=0x00700000
    incoming=(regs[16],regs[29],regs[31])
    pc=BOOTLESS_HEAD
    pending=None
    calls=[]
    visited=[]
    for _ in range(40):
        if pc==RUN_ILINK:
            assert pending is None
            return {'calls':calls,'visited':visited,'memory':memory,'state':regs,
                    'incoming':incoming}
        if pc==MEMALIGN:
            calls.append((regs[4],regs[5]))
            return_pc = regs[31]
            regs[2]=returned
            # Caller-saved registers are not preserved across memalign.
            for reg in (4,5,8,9,10,11,12,13,14,15,24,25,31):
                regs[reg] = 0xF0000000 + reg
            pc,pending=return_pc,None
            continue
        if pc==POINTER:
            raise AssertionError('executed mailbox data as code')
        if pc not in instruction:
            raise AssertionError(f'executed outside candidate padding: {pc:#x}')
        visited.append(pc)
        word=instruction[pc]
        op=word>>26
        rs=(word>>21)&31
        rt=(word>>16)&31
        rd=(word>>11)&31
        fn=word&63
        imm=word&0xffff
        simm=imm-0x10000 if imm&0x8000 else imm
        next_pc=pc+4
        new_branch=None
        if word==0:
            pass
        elif op==15:
            regs[rt]=imm<<16
        elif op==13:
            regs[rt]=regs[rs]|imm
        elif op==35:
            addr=regs[rs]+simm
            if addr!=POINTER:raise AssertionError(f'unexpected read {addr:#x}')
            regs[rt]=memory[addr]
        elif op==43:
            addr=regs[rs]+simm
            if addr!=POINTER:raise AssertionError(f'unexpected write {addr:#x}')
            memory[addr]=regs[rt]
        elif op==5:
            if regs[rs]!=regs[rt]:
                new_branch=pc+4+simm*4
            else:
                new_branch=pc+8
        elif op in (2,3):
            target=((pc+4)&0xf0000000)|((word&0x03ffffff)<<2)
            if op==3:
                regs[31]=pc+8
            new_branch=target
        elif op==0 and fn==37:
            regs[rd]=regs[rs]|regs[rt]
        else:
            raise AssertionError(f'unexpected instruction {word:#010x} @ {pc:#010x}')
        if pending is not None and new_branch is not None:
            raise AssertionError('branch nested in delay slot')
        regs[0]=0
        if pending is not None:
            pc,pending=pending,None
        else:
            pc,pending=next_pc,new_branch
    raise AssertionError('candidate failed to terminate in runILink')


class LateNativeGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image=compile_candidate()

    def test_exact_compiled_spans(self):
        self.assertEqual((len(self.image['head']),len(self.image['body'])),(28,32))
        self.assertEqual(self.image['head_sha256'],
                         '41b867ebe4201e903f2c1253df71665106ac38f46b55c1120364bdffe1f32eed')
        self.assertEqual(self.image['body_sha256'],
                         '21bcb14f7ecffbe0a2ead549b54ff7fd64dbdc20c4cc7581890d9e11ec9a23dd')
        self.assertEqual(self.image['dispatch_jal'],0x0c0a1609)
        self.assertFalse(self.image['safe_for_production'])
        self.assertFalse(self.image['live_execution_verified'])

    def test_original_core_preflight(self):
        core=Path(os.environ.get('GT3_ORIGINAL_CORE_DECODED','/missing-private-original-core'))
        if not core.is_file():self.skipTest('private original GT3 CORE not present')
        self.assertTrue(original_core_admission(core.read_bytes()))

    def test_core_unsupported_or_cave_modified_refused(self):
        core=Path(os.environ.get('GT3_ORIGINAL_CORE_DECODED','/missing-private-original-core'))
        if not core.is_file():self.skipTest('private original GT3 CORE not present')
        stock=core.read_bytes()
        with self.assertRaisesRegex(ValueError,'original CORE'):
            original_core_admission(bytes(len(stock)))
        for addr in (BOOTLESS_HEAD,BOOTLESS_BODY,DISPATCH):
            modified=bytearray(stock)
            modified[addr-0x100000]^=1
            with self.subTest(address=hex(addr)),self.assertRaises(ValueError):
                original_core_admission(modified)

    def test_first_entry_native_owned_allocation_and_original_fallback(self):
        state=execute_once(self.image,{POINTER:0})
        self.assertEqual(state['calls'],[(64,32768)])
        self.assertEqual(state['memory'][POINTER],HISTORICAL_POINTER)
        regs=state['state']
        self.assertEqual((regs[4],regs[16],regs[29],regs[31]),
                         (0x01234567,0x01234567,0x00700000,DISPATCH+8))
        self.assertNotIn(POINTER,state['visited'])

    def test_reentry_guard_skips_second_allocation_and_does_not_write_pointer(self):
        memory={POINTER:0}
        first=execute_once(self.image,memory)
        self.assertEqual(len(first['calls']),1)
        second=execute_once(self.image,memory,returned=0x00A00000)
        self.assertEqual(second['calls'],[])
        self.assertEqual(memory[POINTER],HISTORICAL_POINTER)
        self.assertEqual(second['state'][4],second['incoming'][0])
        self.assertEqual(second['state'][31],second['incoming'][2])

    def test_failed_allocation_never_publishes_nonzero_pointer(self):
        memory={POINTER:0}
        failed=execute_once(self.image,memory,returned=0)
        self.assertEqual(failed['calls'],[(64,32768)])
        self.assertEqual(memory[POINTER],0)
        self.assertEqual(execute_once(self.image,memory,returned=HISTORICAL_POINTER)['calls'],
                         [(64,32768)])

    def test_header_checks(self):
        self.assertTrue(verify_native_allocation(HISTORICAL_POINTER,
                                                 (0x0098EEC0,0x00996F00,0xffffffff,0xffffffff)))
        for pointer,header in [
            (0,(0,0,0,0)),(HISTORICAL_POINTER+4,(0,0x00996F00,0xffffffff,0xffffffff)),
            (HISTORICAL_POINTER,(0,0x00996F00,0,0xffffffff)),
            (HISTORICAL_POINTER,(0,0x00990000,0xffffffff,0xffffffff)),
            (HISTORICAL_POINTER,(0,0x00996F01,0xffffffff,0xffffffff)),
            (0x01efffc0,(0,0x01f00000,0xffffffff,0xffffffff))]:
            with self.subTest(pointer=hex(pointer),header=header):
                with self.assertRaises(ValueError): verify_native_allocation(pointer,header)

    def test_static_scan_detects_original_branch_into_padding(self):
        core=Path(os.environ.get('GT3_ORIGINAL_CORE_DECODED','/missing-private-original-core'))
        if not core.is_file():self.skipTest('private original GT3 CORE not present')
        stock=core.read_bytes()
        # This third apparently empty 24-byte span is reached by a real loop.
        self.assertTrue(references(stock,0x00272ED4,0x00272EEC))
        self.assertEqual(references(stock,BOOTLESS_HEAD,BOOTLESS_HEAD+28),[])
        self.assertEqual(references(stock,BOOTLESS_BODY,BOOTLESS_BODY+32),[])


if __name__=='__main__':unittest.main()
