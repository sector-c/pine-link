"""Run the blocking-completion handoff in an emulated MIPS CPU with a model
EE kernel (semaphores, alarms) and a model host that acks after N alarm ticks.

Offline only. The kernel model follows the PS2 BIOS syscall numbers the game's
own wrappers use (CreateSema 0x40, SignalSema 0x42, iSignalSema -0x43,
WaitSema 0x44) and models the game's SetTimerAlarm (EX 0x182db0, JP 0x182ef0):
the handler gets the record in a3 and returns the bus clocks to the next call,
or 0 to stop. Real timer latency, thread priorities and the IOP are not modeled.
"""
import struct
import unittest
from pathlib import Path

try:
    import unicorn as uc
    from unicorn import mips_const as M
except ImportError:  # optional research dependency
    uc = None

from arcade_profiles import EX, JP
from research.cobra_runtime_trial import BLOCKING, layout_for

MASK = 0xffffffff
# rev: tx ctx, rx ctx, routine start, WaitSema, SignalSema, timed sleep wrappers
PROFILES = {
    'EX': (EX, 0xc73080, 0xc73900, 0x259a98, 0x1770a0, 0x177080, 0x1780d8, 0x182db0),
    'JP': (JP, 0xc73280, 0xc73b00, 0x259c18, 0x1771e0, 0x1771c0, 0x178218, 0x182ef0),
}
RETURN, HANDLER_RETURN = 0x100000, 0x100010
LOCK = 5
SLEEP_NR = 0x7fff
ALARM_NR = 0x7ffe  # model SetTimerAlarm entry
TICK = 73728        # 0.5 ms of 147.456 MHz bus clock


def shim(rev, build='blocking'):
    return bytes.fromhex(Path(__file__).with_name(f'cobra_handoff_{build}_{rev.lower()}.hex').read_text())


class Parked(Exception):
    """The thread entered the fault-retention sleep loop."""


class Machine:
    def __init__(self, rev, *, ack_after=0, alarm_fails=False, build='blocking', ring=None):
        profile, self.tx, self.rx, self.start, wait, signal, sleep, alarm = PROFILES[rev]
        code = shim(rev, build)
        self.layout = layout_for(profile, code)
        self.u = uc.Uc(uc.UC_ARCH_MIPS, uc.UC_MODE_MIPS64 | uc.UC_MODE_LITTLE_ENDIAN)
        self.u.mem_map(0, 0x1000000)
        self.u.mem_write(self.start, self.layout.image(code, self.start))
        if ring is not None: self.u.mem_write(0xc0000, ring)
        for addr, nr in ((wait, 0x44), (signal, 0x42), (sleep, SLEEP_NR), (alarm, ALARM_NR)):
            # li v1,nr ; syscall ; jr ra ; nop   (the game's wrapper shape)
            self.u.mem_write(addr, struct.pack('<4I', 0x24030000 | (nr & 0xffff), 0xc, 0x03e00008, 0))
        self.u.mem_write(RETURN, bytes(32))
        for ctx in (self.tx, self.rx):
            self.w(ctx+0x10, 0x80001201); self.w(ctx+0x30, 0x840); self.w(ctx+0x28, LOCK)
        self.sema = {LOCK: 1}; self.alarms = []; self.next_alarm = 1
        self.events = []; self.ticks = 0; self.ack_after = ack_after
        self.alarm_fails = alarm_fails; self.blocked = None
        self.u.hook_add(uc.UC_HOOK_INTR, self.syscall)

    def w(self, a, v): self.u.mem_write(a, struct.pack('<I', v & MASK))
    def r(self, a): return struct.unpack('<I', self.u.mem_read(a, 4))[0]
    def reg(self, n, v=None):
        rid = getattr(M, f'UC_MIPS_REG_{n}')
        if v is None: return self.u.reg_read(rid)
        self.u.reg_write(rid, v & 0xffffffffffffffff)

    def record(self, lane): return self.start + self.layout.record + self.layout.stride*(lane == 'rx')

    def syscall(self, u, intno, _):
        if intno != 17:
            # EE-only `ei` after iSignalSema: a reserved instruction to this CPU model.
            pc = self.reg('PC')
            if self.r(pc) != 0x42000038 and self.r(pc+4) == 0x42000038: pc += 4
            assert self.r(pc) == 0x42000038, f'unexpected exception {intno} at {pc:#x}: {self.r(pc):#x}'
            self.events.append('ei'); self.reg('PC', pc+4); return
        nr = self.reg(3) & MASK; nr = nr - (1 << 32) if nr & 0x80000000 else nr
        a0, a1, a2 = (self.reg(i) & MASK for i in (4, 5, 6))
        pc = self.reg('PC'); result = 0  # unicorn reports the instruction after syscall
        if nr == 0x40:
            count, maxc, init = struct.unpack('<3I', u.mem_read(a0, 12))
            assert (maxc, init) == (1, 0), 'completion semaphore must be binary, initially 0'
            result = 7 + len(self.sema); self.sema[result] = 0; self.events.append('create')
        elif nr == 0x44:
            self.events.append(('wait', a0))
            if self.sema[a0] > 0: self.sema[a0] -= 1
            else:
                self.blocked = (a0, pc); u.emu_stop(); return
        elif nr in (0x42, -0x43):
            self.events.append(('signal' if nr > 0 else 'isignal', a0)); self.sema[a0] += 1
        elif nr == ALARM_NR:
            self.events.append('alarm')
            assert a0 == TICK and a1 == self.start + self.layout.handler
            if self.alarm_fails: result = 0x80008005 - (1 << 32)
            else: self.alarms.append((a1, a2)); result = self.next_alarm; self.next_alarm += 1
        elif nr == SLEEP_NR:
            raise Parked()
        else:
            raise AssertionError(f'unexpected syscall {nr:#x}')
        self.reg(2, result)

    def run(self, pc, until):
        self.reg('PC', pc)
        self.u.emu_start(pc, until, count=10000)

    def tick(self):
        """One alarm period: the host may ack, then due alarms fire."""
        self.ticks += 1
        for lane in ('tx', 'rx'):
            rec = self.record(lane)
            if self.r(rec) != self.r(rec+4) and self.ticks >= self.ack_after:
                self.w(rec+20, 0); self.w(rec+4, self.r(rec))  # Port.complete order
        due, self.alarms = self.alarms, []
        for handler, arg in due:
            self.reg(7, arg); self.reg(29, 0xf00000); self.reg(31, HANDLER_RETURN)
            self.run(handler, HANDLER_RETURN)
            again = self.reg(2) & 0xffffffffffffffff
            if again:
                assert again == TICK; self.events.append('rearm'); self.alarms.append((handler, arg))

    def call(self, lane='tx', op=14, send=128, reply=64, **bad):
        ctx = self.tx if lane == 'tx' else self.rx
        regs = dict(A0=ctx, A1=op, A2=0, A3=ctx+64, T0=send, T1=ctx+64, T2=reply, T3=0)
        regs.update(bad)
        for k, v in regs.items(): self.reg(k, v)
        self.reg(29, 0xe00000); self.w(0xe00000, 0); self.reg(31, RETURN)
        self.run(self.start, RETURN)
        while self.blocked:
            sema, resume = self.blocked
            thread = self.u.context_save()  # handlers run on the same model CPU
            for _ in range(100000):
                if self.sema[sema]: break
                self.tick()
            else: raise AssertionError('never woken')
            self.sema[sema] -= 1; self.blocked = None
            self.u.context_restore(thread)
            self.reg(2, 0); self.run(resume, RETURN)
        return self.reg(2) & MASK


@unittest.skipIf(uc is None, 'unicorn not installed')
class BlockingHandoffTests(unittest.TestCase):
    def test_layout_and_handler_entry(self):
        for rev in PROFILES:
            m = Machine(rev)
            self.assertEqual(m.layout, BLOCKING)
            self.assertEqual(m.r(m.start+BLOCKING.handler), 0x8ce80000)  # lw $8,0($7)
            for lane in ('tx', 'rx'):
                rec = m.record(lane)
                self.assertEqual(m.r(rec+28), MASK)
                self.assertEqual(m.r(rec+32), m.start+BLOCKING.handler)
            self.assertEqual([m.r(m.start+600+4*i) for i in range(6)], [0, 1, 0, 0, 0, 0])

    def test_one_wait_woken_once_when_host_acks(self):
        for rev in PROFILES:
            for lane in ('tx', 'rx'):
                m = Machine(rev, ack_after=6)
                self.assertEqual(m.call(lane), 0)
                rec = m.record(lane); sema = m.r(rec+28)
                self.assertEqual((m.r(rec), m.r(rec+4), m.r(rec+24)), (1, 1, 0))
                self.assertEqual(m.events, [('wait', LOCK), 'create', 'alarm', ('wait', sema),
                                            *['rearm']*5, ('isignal', sema), 'ei', ('signal', LOCK)])
                self.assertEqual(m.sema, {LOCK: 1, sema: 0})

    def test_semaphore_created_once_and_reused(self):
        m = Machine('EX', ack_after=0)
        for n in range(1, 4):
            m.ack_after = m.ticks + 3
            self.assertEqual(m.call(), 0)
            self.assertEqual(m.r(m.record('tx')+4), n)
        self.assertEqual(m.events.count('create'), 1)
        self.assertEqual(sum(1 for e in m.events if e[0] == 'isignal'), 3)
        self.assertTrue(all(v == (1 if k == LOCK else 0) for k, v in m.sema.items()))

    def test_ack_before_arm_needs_no_alarm(self):
        m = Machine('JP', ack_after=0)
        rec = m.record('tx')
        # Model a host that completes immediately: ack as soon as seq is published.
        hook = m.u.hook_add(uc.UC_HOOK_MEM_WRITE, lambda u, a, addr, size, v, _: (
            u.mem_write(rec+4, struct.pack('<I', v)) if addr == rec else None), begin=rec, end=rec+3)
        self.assertEqual(m.call(), 0)
        self.assertNotIn('alarm', m.events)
        self.assertEqual(m.events, [('wait', LOCK), 'create', ('signal', LOCK)])

    def test_failed_alarm_faults_with_lock_retained(self):
        m = Machine('EX', ack_after=50, alarm_fails=True)
        with self.assertRaises(Parked): m.call()
        rec = m.record('tx')
        self.assertEqual(m.r(rec+24), MASK)
        self.assertNotIn(('signal', LOCK), m.events)  # lock retained, session must be disposed

    def test_invalid_requests_untouched(self):
        for bad in (dict(A2=1), dict(T3=1), dict(T0=0x880), dict(T2=0), dict(T1=0)):
            m = Machine('EX', ack_after=1)
            self.assertEqual(m.call(**bad), MASK)
            self.assertEqual(m.events, [])

    def test_existing_fault_retained(self):
        m = Machine('EX', ack_after=1); m.w(m.record('tx')+24, MASK)
        with self.assertRaises(Parked): m.call()
        self.assertEqual(m.events, [('wait', LOCK)])


if __name__ == '__main__':
    unittest.main()
