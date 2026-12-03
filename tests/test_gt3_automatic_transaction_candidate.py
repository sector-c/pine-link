"""Run linked candidate words in an offline instruction-subset interpreter.

This is not R5900 or PCSX2 cache/interrupt/scheduler emulation. External cache
calls are recorded and return; no emulator or running process is accessed.
"""
import struct
import unittest

from research.gt3.automatic_transaction_candidate import build_candidate, ENTRY, READY, STATUS_ADDR

STOCK = 0x00114fc0
CACHE = 0x00285ee0
EARLY = 0x00102ac8
EARLY_WORD = 0x0c09b94c


def s32(v):
    v &= 0xffffffff
    return v if v < 0x80000000 else v-0x100000000


def run(package, *, state=0, corrupt=None, after_cache=None, after_store=None):
    mem = {ENTRY+i*4:w for i,(w,) in enumerate(struct.iter_unpack('<I',package['code']))}
    mem.update({a:(new if state==2 else old) for a,old,new in package['hooks']})
    mem.update({READY:ENTRY, STATUS_ADDR:state, EARLY:EARLY_WORD,
                0x00352cb4:0,0x00352cb8:0x111111,0x00352cc0:0,0x004ab238:0,0x004ab23c:0})
    mem.update(corrupt or {})
    regs = [i*0x123456789 for i in range(32)]
    regs[29],regs[31] = 0x00700000,0x001152d4
    before = tuple(regs)
    pc, pending = ENTRY, None
    events = []
    hooks = {a for a,_,_ in package['hooks']}
    fault_visits = {}
    for _ in range(4000):
        if pc==STOCK:
            return 'stock',mem,events,before,tuple(regs)
        if pc==CACHE:
            events.append(('cache',regs[4]))
            if after_cache: after_cache(mem, regs[4])
            for r in (2,3,4,5,6,7,8,9,10,11,12,13,14,15,24,25):
                regs[r]=0x11223344+r
            pc,pending=regs[31],None
            continue
        if mem[STATUS_ADDR]==3:
            fault_visits[pc]=fault_visits.get(pc,0)+1
            if fault_visits[pc]>2:
                return 'fault',mem,events,before,tuple(regs)
        w=mem[pc]
        op,rs,rt,rd,fn=w>>26,(w>>21)&31,(w>>16)&31,(w>>11)&31,w&63
        imm=w&0xffff
        simm=imm-65536 if imm&0x8000 else imm
        jump=None
        if w==0 or (op==0 and fn==15): pass
        elif op==15: regs[rt]=s32(imm<<16)
        elif op==13: regs[rt]=regs[rs]|imm
        elif op==9: regs[rt]=s32(regs[rs]+simm)
        elif op in (35,55):
            v=mem[regs[rs]+simm]
            regs[rt]=s32(v) if op==35 else v
        elif op in (43,63):
            addr=regs[rs]+simm
            mem[addr]=regs[rt]&0xffffffff if op==43 else regs[rt]
            if addr==STATUS_ADDR or addr in hooks:
                events.append(('store',addr,mem[addr]))
                if after_store: after_store(mem,addr)
        elif op in (4,5):
            taken=(regs[rs]==regs[rt]) if op==4 else (regs[rs]!=regs[rt])
            jump=pc+4+4*simm if taken else pc+8
        elif op in (2,3):
            if op==3: regs[31]=pc+8
            jump=((pc+4)&0xf0000000)|((w&0x3ffffff)<<2)
        else: raise AssertionError(f'unhandled {w:#010x} at {pc:#010x}')
        regs[0]=0
        if pending is not None and jump is not None: raise AssertionError('branch in delay slot')
        pc,pending=(pending if pending is not None else pc+4),jump
    raise AssertionError('execution budget exceeded')


class TransactionCandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.pkg=build_candidate()

    def test_new_build_fits_reserved_layout(self):
        self.assertLess(ENTRY+len(self.pkg['code']),READY)
        self.assertEqual(len(self.pkg['hooks']),13)
        self.assertFalse(self.pkg['safe_to_install'] or self.pkg['live_execution_verified'])

    def test_first_install_exact_words_and_order(self):
        end,mem,events,before,after=run(self.pkg)
        self.assertEqual(end,'stock')
        self.assertEqual(events,[('store',STATUS_ADDR,1)] +
                         [('store',a,new) for a,_,new in self.pkg['hooks']] +
                         [('cache',0),('cache',2),('store',STATUS_ADDR,2)])
        self.assertEqual(mem[EARLY],EARLY_WORD)
        for reg in (4,5,6,7,16,17,18,19,29,31):
            self.assertEqual(before[reg],after[reg])

    def test_every_wrong_original_site_rejected_before_hook_write(self):
        for addr,old,_ in self.pkg['hooks']:
            with self.subTest(addr=hex(addr)):
                end,mem,events,_,_=run(self.pkg,corrupt={addr:old^1})
                self.assertEqual((end,mem[STATUS_ADDR]),('fault',3))
                self.assertEqual(events,[('store',STATUS_ADDR,1),('store',STATUS_ADDR,3)])

    def test_wrong_ready_early_binding_and_driver_rejected(self):
        for corrupt in ({READY:0},{EARLY:0},{0x00352cb4:1},{0x00352cb8:0},
                        {0x00352cc0:1},{0x004ab238:1},{0x004ab23c:1}):
            end,mem,events,_,_=run(self.pkg,corrupt=corrupt)
            self.assertEqual((end,mem[STATUS_ADDR]),('fault',3))
            self.assertTrue(all(e[0]=='store' and e[1]==STATUS_ADDR for e in events))

    def test_repeat_entry_verifies_without_rewriting(self):
        end,mem,events,_,_=run(self.pkg,state=2)
        self.assertEqual((end,mem[STATUS_ADDR],events),('stock',2,[]))

    def test_corrupt_installed_inventory_rejected(self):
        addr,_,new=self.pkg['hooks'][3]
        end,mem,events,_,_=run(self.pkg,state=2,corrupt={addr:new^1})
        self.assertEqual((end,mem[STATUS_ADDR],events),('fault',3,[('store',STATUS_ADDR,3)]))

    def test_interrupted_or_unknown_status_rejected(self):
        for state in (1,3,255):
            end,mem,events,_,_=run(self.pkg,state=state)
            self.assertEqual((end,mem[STATUS_ADDR],events),('fault',3,[('store',STATUS_ADDR,3)]))

    def test_failed_readback_does_not_publish_installed(self):
        addr,_,new=self.pkg['hooks'][-1]
        def corrupt(mem,mode):
            if mode==2: mem[addr]=new^1
        end,mem,events,_,_=run(self.pkg,after_cache=corrupt)
        self.assertEqual((end,mem[STATUS_ADDR]),('fault',3))
        self.assertNotIn(('store',STATUS_ADDR,2),events)

    def test_recheck_binding_and_pointer_after_cache(self):
        for addr in (EARLY,READY):
            end,mem,events,_,_=run(self.pkg,after_cache=lambda m,mode: m.update({addr:0}))
            self.assertEqual((end,mem[STATUS_ADDR]),('fault',3))
            self.assertNotIn(('store',STATUS_ADDR,2),events)

    def test_interruption_during_writes_blocks_further_writes(self):
        first=self.pkg['hooks'][0][0]
        def interrupt(mem,addr):
            if addr==first: mem[STATUS_ADDR]=3
        end,mem,events,_,_=run(self.pkg,after_store=interrupt)
        self.assertEqual((end,mem[STATUS_ADDR]),('fault',3))
        self.assertEqual(events,[('store',STATUS_ADDR,1),('store',first,self.pkg['hooks'][0][2]),('store',STATUS_ADDR,3)])


if __name__=='__main__': unittest.main()
