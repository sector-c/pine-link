"""Offline tests for the shared LIBNET handoff shim (research/libnet).

Build checks need clang with MIPS support. The Tekken 5 DR build runs in an
emulated MIPS CPU (unicorn, optional) with a model kernel, like the Cobra and
TC4 handoff tests. Set T5DR_RAM_DUMPS to the folder holding
ted1_0x100000-0x1000000.bin(.gz) and tedl_... to check the Tekken tables
against the game code.
"""
import gzip
import hashlib
import os
import shutil
import struct
import unittest
from pathlib import Path

try:
    import unicorn as uc
    from unicorn import mips_const as M
except ImportError:  # optional research dependency
    uc = None

from research.libnet import build as libnet

CLANG = shutil.which('clang')
TC4_BLOCKING_SHA256 = '99da336b6df31c32cf7d6d62057dc6eef2b4ad6398c7140e9f859a99ecaa82d3'  # 504 bytes
SUPPORTED = {'cobra_ex': ('poll', 'blocking', 'nonblocking'), 'cobra_jp': ('poll', 'blocking', 'nonblocking'),
             'tc4': ('poll', 'blocking', 'nonblocking'),
             't5dr_ted1': ('poll', 'blocking'), 't5dr_tedl': ('poll', 'blocking')}


def table(game):
    """The #define values of one game table."""
    out = {}
    for line in libnet.table(game).read_text().splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0] == '#define' and parts[2].startswith('0x'):
            out[parts[1]] = int(parts[2], 16)
        elif len(parts) >= 2 and parts[0] == '#define':
            out[parts[1]] = parts[2] if len(parts) > 2 else True
    return out


@unittest.skipUnless(CLANG, 'MIPS clang toolchain not installed')
class BuildTests(unittest.TestCase):
    def test_every_pinned_image_is_reproduced(self):
        self.assertEqual(libnet.check(), [])

    def test_tc4_blocking_unchanged(self):
        code, syms = libnet.handoff('tc4', 'blocking')
        self.assertEqual((len(code), hashlib.sha256(code).hexdigest()), (504, TC4_BLOCKING_SHA256))

    def test_every_table_builds_and_fits(self):
        self.assertEqual(sorted(SUPPORTED), libnet.games())
        for game, modes in SUPPORTED.items():
            for mode in modes:
                code, syms = libnet.handoff(game, mode)
                self.assertLessEqual(len(code), libnet.FOOTPRINT, (game, mode))
                self.assertIn('unlock', syms)
                if mode != 'poll':
                    self.assertIn('handler', syms)
                if mode == 'nonblocking':
                    self.assertLessEqual(len(libnet.fast_path(game)), 0x1000-0x80)

    def test_unsupported_mode_is_refused(self):
        with self.assertRaises(Exception):
            libnet.handoff('t5dr_ted1', 'nonblocking')
        with self.assertRaises(ValueError):
            libnet.handoff('no_such_game', 'blocking')

    def test_cobra_layouts_match_the_host(self):
        from research.cobra_runtime_trial import BLOCKING, NONBLOCKING, POLL
        for rev in ('cobra_ex', 'cobra_jp'):
            for mode, layout in (('poll', POLL), ('blocking', BLOCKING), ('nonblocking', NONBLOCKING)):
                code, syms = libnet.handoff(rev, mode)
                self.assertLessEqual(len(code), layout.code_bytes)
                self.assertEqual(syms.get('handler', 0), layout.handler)

    def test_tc4_sizes_match_the_host(self):
        from research.tc4.stage_rpc_handoff import END, ENTRY, shim_bytes
        self.assertEqual(END-ENTRY, libnet.FOOTPRINT)
        self.assertEqual(table('tc4')['LN_ROUTINE'], ENTRY)
        for mode, size in (('poll', 360), ('blocking', 504), ('nonblocking', 536)):
            self.assertEqual(len(shim_bytes(completion=mode)), size)


# ---- Tekken 5 DR: the mailbox-table contract in an emulated CPU ----

T = 't5dr_ted1'
LOCK, SEMA, RETURN, STACK = 7, 9, 0x00fff000, 0x00e00000
SLOT, SLOTS = 64, 16
SLEEP_NR = 0x7ffd
SERVICE = 0x80001201
EE_ONLY = {0x42000039: 'di', 0x42000038: 'ei'}


class Machine:
    """The T5DR blocking build at its routine address with a model kernel.
    The model host acks a request when the game thread blocks on it."""
    def __init__(self, ack=True, result=0x44, mode='blocking', on_sleep=None):
        g = table(T)
        self.g = g; self.ack = ack; self.result = result; self.on_sleep = on_sleep
        self.code, self.syms = libnet.handoff(T, mode)
        self.u = uc.Uc(uc.UC_ARCH_MIPS, uc.UC_MODE_MIPS64 | uc.UC_MODE_LITTLE_ENDIAN)
        self.u.mem_map(0, 0x1000000)
        self.u.mem_write(g['LN_ROUTINE'], self.code)
        for addr, nr in ((g['LN_WAIT_SEMA'], 0x44), (g['LN_SIGNAL_SEMA'], 0x42), (g['LN_SET_ALARM'], 0x7ffe), (g['LN_SLEEP'], SLEEP_NR)):
            self.u.mem_write(addr, struct.pack('<4I', 0x24030000 | nr, 0xc, 0x03e00008, 0))
        self.u.mem_write(RETURN, bytes(32))
        self.events = []
        self.u.hook_add(uc.UC_HOOK_INTR, self.trap)
        # EE-only di/ei are reserved instructions to this CPU model: step over them.
        for off in range(0, len(self.code), 4):
            word = struct.unpack_from('<I', self.code, off)[0]
            if word in EE_ONLY:
                addr = g['LN_ROUTINE']+off
                self.u.hook_add(uc.UC_HOOK_CODE, self.ee_only, begin=addr, end=addr)

    def ee_only(self, u, addr, size, _):
        self.events.append(EE_ONLY[self.r(addr)]); self.reg('PC', addr+4)

    def w(self, a, v): self.u.mem_write(a, struct.pack('<I', v & 0xffffffff))
    def r(self, a): return struct.unpack('<I', self.u.mem_read(a, 4))[0]
    def reg(self, n, v=None):
        rid = getattr(M, f'UC_MIPS_REG_{n}')
        if v is None: return self.u.reg_read(rid) & 0xffffffff
        self.u.reg_write(rid, v & 0xffffffffffffffff)
    def slot(self, i): return self.g['LN_TABLE']+i*SLOT

    def host(self):
        """The model host answers every published request."""
        for i in range(SLOTS if self.ack else 0):
            mb = self.slot(i)
            if self.r(mb) != self.r(mb+4) and self.r(mb+40) and not self.r(mb+24):
                buf = self.r(mb+44); self.w(buf, 0x1234)  # the reply goes in the caller's buffer
                self.w(mb+20, self.result); self.w(mb+4, self.r(mb))

    def context(self, ctx, service=SERVICE, size=0x840, sema=LOCK):
        """A heap context as sceSifMBind leaves it (service, semaphore, buffer size)."""
        self.w(ctx+0x10, service); self.w(ctx+0x28, sema); self.w(ctx+0x30, size)
        return ctx

    def trap(self, u, intno, _):
        pc = self.reg('PC')
        assert intno == 17, f'unexpected exception {intno} near {pc:#x}'
        nr, a0 = self.reg(3), self.reg(4); result = 0
        if nr == 0x44:
            self.events.append(('wait', a0))
            if a0 != LOCK: self.host()
        elif nr == SLEEP_NR:
            self.events.append(('sleep', a0))
            if self.on_sleep: self.on_sleep(self)
            self.host()
        elif nr == 0x42: self.events.append(('signal', a0))
        elif nr == 0x40: result = SEMA; self.events.append('create')
        elif nr == 0x7ffe: result = 1; self.events.append(('alarm', self.reg(5), self.reg(6)))
        elif nr == 0xffffffbd: self.events.append(('isignal', a0))
        else: raise AssertionError(f'syscall {nr:#x} at {pc:#x}')
        self.reg(2, result)

    def call(self, ctx, op, buf, send=64, recv=64, end=0, mode=0, end_fn=0, rbuf=None, end_arg=0, count=20000):
        for k, v in dict(A0=ctx, A1=op, A2=mode, A3=buf, T0=send, T1=buf if rbuf is None else rbuf,
                         T2=recv, T3=end_fn).items(): self.reg(k, v)
        self.w(STACK, end_arg)
        self.reg('SP', STACK); self.reg('RA', RETURN)
        self.u.emu_start(self.g['LN_ROUTINE'], RETURN, count=count)
        return self.reg(2)


@unittest.skipUnless(CLANG and uc, 'clang and unicorn required')
class Tekken5MailboxTableTests(unittest.TestCase):
    def test_call_claims_a_slot_completes_and_releases_it(self):
        m = Machine(); ctx = m.context(0x5a0000); buf = 0x5b0040
        self.assertEqual(m.call(ctx, 1, buf, send=0x80, recv=0x40), 0x44)
        mb = m.slot(0)
        self.assertEqual([m.r(mb+o) for o in (0, 4, 8, 12, 16, 20, 24, 28, 36, 40, 44)],
                         [1, 1, 1, 0x80, 0x40, 0x44, 0, SEMA+1, SEMA, 0, buf])
        self.assertEqual(m.r(buf), 0x1234)
        self.assertEqual(m.events, [('wait', LOCK), 'di', 'ei', 'create',
                                    ('alarm', m.g['LN_ROUTINE']+m.syms['handler'], mb), ('wait', SEMA), ('signal', LOCK)])

    def test_slots_count_calls_in_flight_not_contexts(self):
        m = Machine()
        for i in range(3*SLOTS):  # contexts pile up across matches on T5DR
            self.assertEqual(m.call(m.context(0x5a0000+i*0x100), 1, 0x5b0000), 0x44, i)
        self.assertEqual((m.r(m.slot(0)), m.r(m.slot(1))), (3*SLOTS, 0))  # slot 0 every time
        self.assertEqual(m.events.count('create'), 1)  # its semaphore is kept

    def test_slot_in_use_by_another_call_is_skipped(self):
        m = Machine(); other = 0x700000
        m.w(m.slot(0)+40, other); m.w(m.slot(0), 3); m.w(m.slot(0)+4, 2)  # a call in flight
        m.call(m.context(0x5a0000), 1, 0x5b0000)
        self.assertEqual((m.r(m.slot(0)+40), m.r(m.slot(0)), m.r(m.slot(1)), m.r(m.slot(1)+40)), (other, 3, 1, 0))

    def test_full_table_waits_for_a_free_slot(self):
        def finish_one(machine):  # another thread's call returns while we sleep
            machine.w(machine.slot(5)+40, 0)
        m = Machine(on_sleep=finish_one)
        for i in range(SLOTS): m.w(m.slot(i)+40, 0x700000+i*0x100)
        self.assertEqual(m.call(m.context(0x5a0000), 1, 0x5b0000), 0x44)
        self.assertEqual(m.events[:6], [('wait', LOCK), 'di', 'ei', ('sleep', 1000), 'di', 'ei'])
        self.assertEqual((m.r(m.slot(5)), m.r(m.slot(5)+40)), (1, 0))

    def test_poll_build_completes_and_releases(self):
        m = Machine(mode='poll'); ctx = m.context(0x5a0000)
        self.assertEqual(m.call(ctx, 4, 0x5b0000, recv=0x840), 0x44)
        self.assertEqual(m.events, [('wait', LOCK), 'di', 'ei', ('sleep', 1000), ('signal', LOCK)])
        self.assertEqual((m.r(m.slot(0)), m.r(m.slot(0)+4), m.r(m.slot(0)+16), m.r(m.slot(0)+40)), (1, 1, 0x840, 0))

    def test_poll_build_gives_up_after_about_30_s(self):
        m = Machine(mode='poll', ack=False); ctx = m.context(0x5a0000)
        m.call(ctx, 4, 0x5b0000, count=2000000)
        self.assertEqual(m.reg(2), 0xffffffff)
        self.assertEqual((m.events.count(('sleep', 1000)), m.r(m.slot(0)+24), m.r(m.slot(0)+40)), (29999, 0xffffffff, ctx))

    def test_entry_checks_refuse_without_locking(self):
        m = Machine(); ctx = m.context(0x5a0000); buf = 0x5b0000
        bad = [dict(mode=1), dict(end_fn=0x100000), dict(end_arg=1), dict(rbuf=buf+0x40),
               dict(send=0x41), dict(recv=0x880), dict(recv=0), dict(buf=buf+4)]
        for kw in bad:
            args = dict(ctx=ctx, op=1, buf=buf); args.update(kw)
            self.assertEqual(m.call(**args), 0xffffffff, kw)
        for setup in (dict(service=0x80001202), dict(size=0x880), dict(sema=-1)):
            m.context(0x5a2000, **setup)
            self.assertEqual(m.call(0x5a2000, 1, buf), 0xffffffff, setup)
        m.context(0x5a2000, size=0x800)  # a static interface context: 0x800-byte buffer
        for kw in (dict(recv=0x840), dict(send=0x840)):
            self.assertEqual(m.call(0x5a2000, 1, buf, **kw), 0xffffffff, kw)
        self.assertEqual(m.events, [])
        self.assertEqual(m.r(m.slot(0)+40), 0)

    def test_static_interface_contexts_are_served(self):
        # TED1/TEDL bind their interface contexts (ops 30, 52, 8, 9, 7...) with a
        # 0x800-byte buffer and the per-thread heap contexts with 0x840.
        m = Machine(); ctx = m.context(0x5a0000, size=0x800)
        self.assertEqual(m.call(ctx, 8, 0x5b0000, recv=0x440), 0x44)
        self.assertEqual((m.r(m.slot(0)+8), m.r(m.slot(0)+16), m.r(m.slot(0)+40)), (8, 0x440, 0))

    def test_stuck_slot_faults_once_and_stays_out_of_use(self):
        m = Machine(); ctx = m.context(0x5a0000)
        m.w(m.slot(0), 5)  # a request the host never acked
        self.assertEqual(m.call(ctx, 1, 0x5b0000), 0xffffffff)
        self.assertEqual((m.r(m.slot(0)+24), m.r(m.slot(0)+40)), (0xffffffff, ctx))
        self.assertEqual(m.events[-1], ('signal', LOCK))
        self.assertEqual(m.call(ctx, 1, 0x5b0000), 0x44)  # the next call takes slot 1
        self.assertEqual(m.r(m.slot(1)), 1)

    def test_alarm_handler(self):
        m = Machine(); mb = m.slot(3); m.w(mb, 4); m.w(mb+4, 3); m.w(mb+36, SEMA)
        handler = m.g['LN_ROUTINE']+m.syms['handler']
        for k, v in dict(A0=1, A1=0, A2=0, A3=mb, SP=STACK, RA=RETURN).items(): m.reg(k, v)
        m.u.emu_start(handler, RETURN, count=100)
        self.assertEqual(m.reg(2), 0x12000)  # not acked: call again in 0.5 ms
        m.w(mb+4, 4); m.reg('RA', RETURN); m.u.emu_start(handler, RETURN, count=100)
        self.assertEqual((m.reg(2), m.events), (0, [('isignal', SEMA), 'ei']))


# ---- Tekken 5 DR tables against the game code ----

DUMPS = os.environ.get('T5DR_RAM_DUMPS')


def dump(name):
    for suffix in ('.bin', '.bin.gz'):
        path = Path(DUMPS)/f'{name}_0x100000-0x1000000{suffix}'
        if path.exists():
            raw = path.read_bytes()
            return gzip.decompress(raw) if suffix.endswith('.gz') else raw
    raise unittest.SkipTest(f'{name} dump not in T5DR_RAM_DUMPS')


@unittest.skipUnless(DUMPS, 'set T5DR_RAM_DUMPS to the folder with the TED1/TEDL EE RAM dumps')
class Tekken5TableTests(unittest.TestCase):
    def test_tables_match_the_game(self):
        for game, name in (('t5dr_ted1', 'ted1'), ('t5dr_tedl', 'tedl')):
            g = table(game); ram = dump(name)
            word = lambda a: struct.unpack_from('<I', ram, a-0x100000)[0]
            jal = lambda target: 0x0c000000 | (target >> 2)
            # syscall stubs: addiu v1,nr; syscall
            self.assertEqual((word(g['LN_WAIT_SEMA']), word(g['LN_WAIT_SEMA']+4)), (0x24030044, 0xc), game)
            self.assertEqual(word(g['LN_SIGNAL_SEMA']), 0x24030042, game)
            # sceSifMCallRpc: one caller, which passes mode 0 and the same buffer twice
            routine_calls = [a for a in range(0x100000, 0x1000000, 4) if word(a) == jal(g['LN_ROUTINE'])]
            self.assertEqual(len(routine_calls), 1, game)
            # it waits on the context semaphore first (jal WaitSema; lw a0,0x28(s2))
            body = [word(g['LN_ROUTINE']+i) for i in range(0, libnet.FOOTPRINT, 4)]
            self.assertIn(jal(g['LN_WAIT_SEMA']), body)
            self.assertEqual(word(g['LN_ROUTINE']+libnet.FOOTPRINT-8), 0x03e00008, game)  # jr ra: 624 bytes
            # the timed sleep arms its alarm through LN_SET_ALARM
            sleep = [word(g['LN_SLEEP']+i) for i in range(0, 0xc8, 4)]
            self.assertIn(jal(g['LN_SET_ALARM']), sleep)
            self.assertIn(jal(g['LN_WAIT_SEMA']), sleep)


if __name__ == '__main__':
    unittest.main()
