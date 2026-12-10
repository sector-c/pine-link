"""Offline tests for the native GT3 i.LINK shim (gt3_shim.S) and its host side.

The shim runs in Unicorn (MIPS64 little-endian) with a model of the BIOS calls
it makes (CreateSema 0x40, CreateThread 0x20, StartThread 0x22, SetAlarm 0xFC,
WaitSema 0x44, iSetAlarm -0xFE, iSignalSema -0x43; GT3's alarm patch). The disc pin test needs
GT3_CORE: the decoded CORE.GT3 image (load address 0x00100000) or CORE.GT3
itself; otherwise it is skipped.
"""
import dataclasses
import hashlib
import os
import random
import shutil
import struct
import subprocess
import tempfile
import unittest
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

try:
    import unicorn as uc
    from unicorn import mips_const as M
except ImportError:  # pragma: no cover
    uc = None

from research.gt3 import gt3_native as g

HERE = Path(__file__).parent
MASK = 0xFFFFFFFF
RET = 0x00F00000
RPC_SERVER = g.GT3_US_110.rpc_server
STACK = 0x00E00000
SEND = 0x0049F140         # g_linkSend
RECV = 0x0049ED40         # g_linkRecv
MSGBUF = 0x004AAF00       # s_pdiSendBuf
REV = g.GT3_US_110
HANDLER = g.REGION + g.CODE + g.HANDLER_OFFSET
SEMF, SEMM, TID = 9, 10, 0x21


class Stop(Exception):
    pass


class Machine:
    def __init__(self):
        self.u = uc.Uc(uc.UC_ARCH_MIPS, uc.UC_MODE_MIPS64 | uc.UC_MODE_LITTLE_ENDIAN)
        self.u.mem_map(0, 0x1000000)
        self.u.mem_write(g.REGION, g.region_image())
        self.u.mem_write(RET, bytes(16))
        self.u.mem_write(RPC_SERVER, struct.pack('<II', 0x03E00008, 0))   # jr ra; nop
        self.w(REV.go_sema, 5)          # a race session exists
        self.u.hook_add(uc.UC_HOOK_INTR, self.syscall)
        self.u.hook_add(uc.UC_HOOK_CODE, self.server, begin=RPC_SERVER, end=RPC_SERVER)
        # EE-only `ei` (0x42000038, the handler's ExitHandler): Unicorn's MIPS lacks it.
        code = g.shim_code()
        for off in range(0, len(code), 4):
            if code[off:off + 4] == struct.pack('<I', 0x42000038):
                self.u.hook_add(uc.UC_HOOK_CODE, self.skip, begin=g.REGION + g.CODE + off, end=g.REGION + g.CODE + off)
        self.ei = 0
        self.events, self.delivered = [], []
        self.on_wait = None
        self.fail = set()
        self.semas = [SEMF, SEMM]

    def w(self, a, v): self.u.mem_write(a, struct.pack('<I', v & MASK))
    def r(self, a): return struct.unpack('<I', self.u.mem_read(a, 4))[0]
    def h(self, off): return self.r(g.REGION + off)
    def hs(self, off, v): self.w(g.REGION + off, v)

    def reg(self, n, v=None):
        rid = getattr(M, 'UC_MIPS_REG_%s' % n)
        if v is None:
            return self.u.reg_read(rid)
        v &= MASK
        self.u.reg_write(rid, v | (0xFFFFFFFF00000000 if v & 0x80000000 else 0))

    def skip(self, u, address, size, _):
        self.ei += 1
        self.reg('PC', address + 4)

    def server(self, u, address, size, _):
        fno = self.reg(4) & MASK
        data = bytes(u.mem_read(self.reg(5) & MASK, self.reg(6) & MASK))
        self.delivered.append((fno, data))

    def syscall(self, u, intno, _):
        assert intno == 17, 'unexpected exception %d' % intno
        nr = self.reg(3) & MASK
        nr = nr - (1 << 32) if nr & 0x80000000 else nr
        a0, a1, a2 = (self.reg(i) & MASK for i in (4, 5, 6))
        result = 0
        if nr == 0x40:
            self.assertEq(struct.unpack('<3I', u.mem_read(a0, 12))[1:], (1, 0))
            result = MASK if 'sema' in self.fail else self.semas.pop(0)
            self.events.append('create')
        elif nr == 0x20:
            param = struct.unpack('<9I', u.mem_read(a0, 36))
            self.assertEq(param[1:6], (g.REGION + g.CODE + g.DELIVER_OFFSET, g.REGION + g.STACK, g.STACK_BYTES,
                                       REV.gp, g.DELIVER_PRIORITY))
            result = MASK if 'thread' in self.fail else TID
            self.events.append('thread')
        elif nr == 0x22:
            self.assertEq(a0, TID)
            self.events.append('start')
        elif nr == 0xFC:
            self.assertEq((a0, a1), (8, HANDLER))
            self.events.append('alarm')
            result = MASK if 'alarm' in self.fail else 1
        elif nr == 0x44:
            self.events.append(('wait', a0))
            if a0 == SEMM and self.events.count(('wait', SEMM)) > 2:
                u.emu_stop()
                raise Stop()
            if self.on_wait:
                self.on_wait(self, a0)
        elif nr == -0xFE:
            self.assertEq((a0, a1), (8, HANDLER))
            self.events.append('ialarm')
            result = MASK if 'ialarm' in self.fail else 2
        elif nr == -0x43:
            self.events.append(('isignal', a0))
        else:
            raise AssertionError('unexpected syscall %#x' % nr)
        self.reg(2, result)

    @staticmethod
    def assertEq(a, b):
        assert a == b, (a, b)

    def run(self, entry, count=400000):
        self.reg(29, STACK)
        self.reg(31, RET)
        self.u.emu_start(entry, RET, count=count)
        assert self.reg('PC') == RET, hex(self.reg('PC'))
        v = self.reg(2) & MASK
        return v - (1 << 32) if v & 0x80000000 else v

    def exchange(self, frame, seq, mode=1):
        self.u.mem_write(SEND, frame)
        self.reg(4, SEND); self.reg(5, RECV); self.reg(6, g.FRAME); self.reg(7, mode); self.reg(8, seq)
        return self.run(g.ENTRY_EXCHANGE)

    def message(self, msg):
        self.u.mem_write(MSGBUF, msg)
        self.reg(4, REV.pdi + 0x68); self.reg(5, 0); self.reg(6, 0); self.reg(7, MSGBUF); self.reg(8, 8)
        return self.run(g.ENTRY_MESSAGE)

    def handler(self):
        self.run(HANDLER, count=2000)

    def deliver(self):
        self.reg(29, STACK)
        try:
            self.u.emu_start(g.REGION + g.CODE + g.DELIVER_OFFSET, RET, count=200000)
        except Stop:
            pass

    def peer_frame(self, seq, data):
        head = self.h(g.H_RXF_HEAD)
        self.u.mem_write(g.REGION + g.RXF + (head % g.FSLOTS) * g.FSLOT, struct.pack('<I', seq) + data)
        self.hs(g.H_RXF_HEAD, head + 1)

    def peer_message(self, msg):
        head = self.h(g.H_RXM_HEAD)
        self.u.mem_write(g.REGION + g.RXM + (head % g.MSLOTS) * g.MSLOT, msg)
        self.hs(g.H_RXM_HEAD, head + 1)

    def sent_frames(self):
        out = []
        for i in range(self.h(g.H_TXF_TAIL), self.h(g.H_TXF_HEAD)):
            raw = bytes(self.u.mem_read(g.REGION + g.TXF + (i % g.FSLOTS) * g.FSLOT, g.FSLOT))
            out.append((struct.unpack_from('<I', raw)[0], raw[4:]))
        return out

    def recv(self, node):
        return bytes(self.u.mem_read(RECV + node * g.FRAME, g.FRAME))


def frame(tag):
    return bytes((tag + i) & 0xFF for i in range(g.FRAME))


@unittest.skipIf(uc is None, 'unicorn not installed')
class ShimTests(unittest.TestCase):
    def setUp(self):
        self.m = Machine()

    def test_exchange_with_peer_frame_present(self):
        m = self.m
        m.u.mem_write(RECV, b'\xEE' * 0x3E0)
        m.peer_frame(7, frame(0x40))
        self.assertEqual(m.exchange(frame(0x10), 7), 0)
        self.assertEqual(m.recv(0), frame(0x10))
        self.assertEqual(m.recv(1), frame(0x40))
        self.assertEqual(bytes(m.u.mem_read(RECV + 2 * g.FRAME, 6 * g.FRAME)), bytes(6 * g.FRAME))
        self.assertEqual(m.sent_frames(), [(7, frame(0x10))])
        self.assertEqual(m.h(g.H_RXF_TAIL), 1)
        self.assertEqual(m.h(g.H_LASTSEQ), 7)
        self.assertEqual(m.events, ['create', 'create', 'thread', 'start', 'alarm'])
        self.assertEqual(m.h(g.H_STARTED), 2)
        self.assertEqual((m.h(g.H_SEMF), m.h(g.H_SEMM), m.h(g.H_TID)), (SEMF, SEMM, TID))
        # started once only
        m.peer_frame(8, frame(0x41))
        self.assertEqual(m.exchange(frame(0x11), 8), 0)
        self.assertEqual(m.events.count('create'), 2)
        self.assertEqual(m.h(g.H_XCHG), 2)

    def test_exchange_waits_for_the_peer_frame(self):
        m = self.m
        def on_wait(mm, sema):
            self.assertEqual(sema, SEMF)
            self.assertEqual(mm.h(g.H_WAITF), 1)
            mm.peer_frame(3, frame(0x50))
        m.on_wait = on_wait
        self.assertEqual(m.exchange(frame(0x20), 3), 0)
        self.assertEqual(m.recv(1), frame(0x50))
        self.assertEqual(m.h(g.H_WAITS), 1)

    def test_older_frames_dropped_newer_kept(self):
        m = self.m
        m.peer_frame(4, frame(1)); m.peer_frame(5, frame(2)); m.peer_frame(6, frame(3))
        self.assertEqual(m.exchange(frame(9), 5), 0)
        self.assertEqual(m.recv(1), frame(2))
        self.assertEqual(m.h(g.H_RXF_TAIL), 2)       # 6 is still there
        self.assertEqual(m.exchange(frame(9), 6), 0)
        self.assertEqual(m.recv(1), frame(3))

    def test_peer_ahead_waits_without_dropping(self):
        m = self.m
        m.peer_frame(11, frame(1))
        def on_wait(mm, sema):
            mm.w(REV.quit, 1)
        m.on_wait = on_wait
        self.assertEqual(m.exchange(frame(9), 10), 1)
        self.assertEqual(m.h(g.H_RXF_TAIL), 0)
        self.assertEqual(m.h(g.H_QUIT), 1)

    def test_first_exchange_drops_previous_session(self):
        m = self.m
        m.peer_frame(400, frame(1)); m.peer_frame(401, frame(2)); m.peer_frame(1, frame(3))
        self.assertEqual(m.exchange(frame(9), 1, mode=0), 0)
        self.assertEqual(m.recv(1), frame(3))
        self.assertEqual(m.h(g.H_RXF_TAIL), 3)

    def test_command_exchange_mode_3(self):
        m = self.m
        m.peer_frame(42, frame(5))
        self.assertEqual(m.exchange(frame(6), 42, mode=3), 0)
        self.assertEqual(m.sent_frames(), [(42, frame(6))])
        self.assertEqual(m.recv(1), frame(5))

    def test_session_end_gives_up(self):
        m = self.m
        def on_wait(mm, sema):
            mm.w(REV.go_sema, 0xFFFFFFFF)
        m.on_wait = on_wait
        self.assertEqual(m.exchange(frame(1), 9), 1)
        m.w(REV.go_sema, 5)
        m.w(REV.quit, 1)
        m.on_wait = None
        self.assertEqual(m.exchange(frame(1), 10), 1)
        self.assertEqual(m.h(g.H_QUIT), 2)

    def test_peer_gone_ends_the_race(self):
        m = self.m
        m.u.mem_write(RECV + g.FRAME, frame(0x30))
        m.hs(g.H_GONE, 1)
        self.assertEqual(m.exchange(frame(0x10), 50), 0)
        got = m.recv(1)
        self.assertEqual(got[0x7B], 0x80)
        self.assertEqual(got[:0x7B], frame(0x30)[:0x7B])
        self.assertEqual(m.recv(0), frame(0x10))

    def test_full_frame_ring_drops(self):
        m = self.m
        m.peer_frame(1, frame(0))
        m.hs(g.H_TXF_HEAD, 8)
        self.assertEqual(m.exchange(frame(0), 1), 0)
        self.assertEqual(m.h(g.H_FDROP), 1)
        self.assertEqual(m.h(g.H_TXF_HEAD), 8)

    def test_start_faults(self):
        for what, code in (('sema', 1), ('thread', 2), ('alarm', 3)):
            m = Machine()
            m.fail.add(what)
            m.peer_frame(1, frame(0))
            self.assertEqual(m.exchange(frame(0), 1), 1, what)
            self.assertEqual(m.h(g.H_FAULT), code, what)
            self.assertEqual(m.h(g.H_STARTED), 1)
            self.assertEqual(m.message(b'\x31' * 8), 0)   # never retried, never published
            self.assertEqual(m.h(g.H_TXM_HEAD), 1)

    def test_message_send_and_full_ring(self):
        m = self.m
        self.assertEqual(m.message(bytes(range(0x30, 0x38))), 0)
        self.assertEqual(bytes(m.u.mem_read(g.REGION + g.TXM, 8)), bytes(range(0x30, 0x38)))
        self.assertEqual((m.h(g.H_TXM_HEAD), m.h(g.H_MSGS)), (1, 1))
        m.hs(g.H_TXM_HEAD, 17)
        self.assertEqual(m.message(b'\x40' * 8), 0)
        self.assertEqual((m.h(g.H_TXM_HEAD), m.h(g.H_MDROP)), (17, 1))

    def test_deliver_thread_hands_messages_to_the_pfwe_server(self):
        m = self.m
        m.peer_message(b'\x31\x01\x02\x03\x04\x05\x06\x07')
        m.peer_message(b'\x41\x09\x08\x07\x06\x05\x04\x03')
        m.hs(g.H_SEMM, SEMM)
        m.hs(g.H_MPOST, 1)
        m.deliver()
        self.assertEqual(m.delivered, [(0xFFFFFFFC, struct.pack('<I', 1) + b'\x31\x01\x02\x03\x04\x05\x06\x07'),
                                       (0xFFFFFFFC, struct.pack('<I', 1) + b'\x41\x09\x08\x07\x06\x05\x04\x03')])
        self.assertEqual((m.h(g.H_RXM_TAIL), m.h(g.H_DELIV), m.h(g.H_MPOST)), (2, 2, 0))

    def test_handler_signals_and_rearms(self):
        m = self.m
        m.hs(g.H_SEMF, SEMF); m.hs(g.H_SEMM, SEMM)
        m.handler()
        self.assertEqual(m.events, ['ialarm'])
        m.peer_message(b'\x10' * 8)
        m.handler(); m.handler()
        self.assertEqual(m.events.count(('isignal', SEMM)), 1)     # posted once until delivered
        m.hs(g.H_WAITF, 1)
        m.handler()
        self.assertNotIn(('isignal', SEMF), m.events)                # nothing to wake for
        m.peer_frame(1, frame(0))
        m.handler()
        self.assertIn(('isignal', SEMF), m.events)
        self.assertEqual(m.h(g.H_WAITF), 0)
        m.hs(g.H_WAITF, 1); m.hs(g.H_RXF_TAIL, 1)
        m.w(REV.go_sema, 0xFFFFFFFF)
        m.handler()
        self.assertEqual(m.events.count(('isignal', SEMF)), 2)       # session over
        self.assertEqual(m.h(g.H_ALARMS), 6)
        self.assertEqual(m.ei, 6)                                     # every pass ends with ExitHandler

    def test_handler_rearm_failure_faults(self):
        m = self.m
        m.fail.add('ialarm')
        m.handler()
        self.assertEqual(m.h(g.H_FAULT), 4)


class Memory:
    """Guest memory model for the host side (PINE words/block/write_words)."""

    def __init__(self, index):
        self.mem = bytearray(0x02000000)
        self.mem[g.REGION:g.REGION + g.REGION_BYTES] = g.region_image(node=index)

    def _a(self, a):
        assert a & 0x80000000
        return a & 0x1FFFFFFF

    def words(self, addrs):
        return tuple(struct.unpack_from('<I', self.mem, self._a(a))[0] for a in addrs)

    def block(self, a, n):
        return bytes(self.mem[self._a(a):self._a(a) + n])

    def write_words(self, entries):
        for a, v in entries:
            struct.pack_into('<I', self.mem, self._a(a), v)

    def g(self, off): return struct.unpack_from('<I', self.mem, g.REGION + off)[0]
    def gs(self, off, v): struct.pack_into('<I', self.mem, g.REGION + off, v)

    def send_frame(self, seq, data):
        head = self.g(g.H_TXF_HEAD)
        struct.pack_into('<I', self.mem, g.REGION + g.TXF + (head % g.FSLOTS) * g.FSLOT, seq)
        o = g.REGION + g.TXF + (head % g.FSLOTS) * g.FSLOT + 4
        self.mem[o:o + g.FRAME] = data
        self.gs(g.H_TXF_HEAD, head + 1)

    def send_message(self, msg):
        head = self.g(g.H_TXM_HEAD)
        o = g.REGION + g.TXM + (head % g.MSLOTS) * g.MSLOT
        self.mem[o:o + 8] = msg
        self.gs(g.H_TXM_HEAD, head + 1)

    def frames(self):
        out = []
        for i in range(self.g(g.H_RXF_TAIL), self.g(g.H_RXF_HEAD)):
            o = g.REGION + g.RXF + (i % g.FSLOTS) * g.FSLOT
            out.append((struct.unpack_from('<I', self.mem, o)[0], bytes(self.mem[o + 4:o + 4 + g.FRAME])))
        self.gs(g.H_RXF_TAIL, self.g(g.H_RXF_HEAD))
        return out

    def messages(self):
        out = [bytes(self.mem[g.REGION + g.RXM + (i % g.MSLOTS) * 8:][:8])
               for i in range(self.g(g.H_RXM_TAIL), self.g(g.H_RXM_HEAD))]
        self.gs(g.H_RXM_TAIL, self.g(g.H_RXM_HEAD))
        return out

    def status(self):
        return self.block(0x80000000 + REV.status, g.STATUS_BYTES), self.words((0x80000000 + REV.reset_nodes,))[0]


class RouterTests(unittest.TestCase):
    def setUp(self):
        self.mem = [Memory(0), Memory(1)]
        self.cons = [g.Console(m, i) for i, m in enumerate(self.mem)]
        for c in self.cons:
            c.attach()

    def test_one_console_is_alone_and_its_traffic_dropped(self):
        router = g.Router([self.cons[0]])
        self.assertEqual(self.mem[0].status(), (g.status_block(0, 1), 1))
        self.mem[0].send_frame(1, frame(1)); self.mem[0].send_message(b'm' * 8)
        router.tick()
        self.assertEqual(router.stats()['dropped'], [[1, 1]])
        self.assertEqual(self.mem[0].g(g.H_TXF_TAIL), 1)

    def test_frames_and_messages_cross_in_order(self):
        router = g.Router(self.cons)
        self.assertEqual(self.mem[0].status(), (g.status_block(0), 2))
        self.assertEqual(self.mem[1].status(), (g.status_block(1), 2))
        self.assertEqual(g.status_block(1)[:16], g.GUIDS[1] + g.GUIDS[0])
        for s in range(1, 4):
            self.mem[0].send_frame(s, frame(s))
        self.mem[1].send_frame(1, frame(0x80))
        self.mem[0].send_message(b'a' * 8); self.mem[1].send_message(b'b' * 8)
        router.tick()
        self.assertEqual(self.mem[1].frames(), [(s, frame(s)) for s in range(1, 4)])
        self.assertEqual(self.mem[0].frames(), [(1, frame(0x80))])
        self.assertEqual(self.mem[1].messages(), [b'a' * 8])
        self.assertEqual(self.mem[0].messages(), [b'b' * 8])

    def test_full_receive_ring_keeps_backlog(self):
        router = g.Router(self.cons)
        for s in range(1, 9):
            self.mem[0].send_frame(s, frame(s))
        router.tick()
        for s in range(9, 12):
            self.mem[0].send_frame(s, frame(s))
        router.tick()
        self.assertEqual(router.stats()['backlog'], [[0, 0], [3, 0]])
        got = self.mem[1].frames()
        router.tick()
        got += self.mem[1].frames()
        self.assertEqual([s for s, _ in got], list(range(1, 12)))

    def test_peer_lost_sets_gone_and_alone(self):
        router = g.Router(self.cons)
        router.remove(1)
        self.assertEqual(self.mem[0].g(g.H_GONE), 1)
        self.assertEqual(self.mem[0].status(), (g.status_block(0, 1), 1))
        again = g.Console(self.mem[1], 1)
        again.attach()
        router.add(again)
        self.assertEqual(self.mem[0].g(g.H_GONE), 0)
        self.assertEqual(self.mem[0].status(), (g.status_block(0), 2))

    def test_status_rewritten_if_the_game_clears_it(self):
        router = g.Router(self.cons)
        self.mem[1].write_words([(0x80000000 + REV.status + 0x40, 1)])
        self.assertEqual(router.topology(), [1])
        self.assertEqual(self.mem[1].status()[0], g.status_block(1))

    def test_faults_and_foreign_writes_stop(self):
        router = g.Router(self.cons)
        self.mem[1].gs(g.H_FAULT, 3)
        with self.assertRaises(RuntimeError):
            router.tick()
        self.mem[1].gs(g.H_FAULT, 0)
        self.mem[0].gs(g.H_TXF_TAIL, 5)
        with self.assertRaises(RuntimeError):
            router.tick()

    def test_code_change_detected(self):
        self.mem[0].mem[g.REGION + g.PACKET:g.REGION + g.PACKET + 12] = b'\x01' * 12   # guest scratch: fine
        self.cons[0].check_code()
        for off in (g.CODE + 8, g.H_HANDLER, g.THREAD_PARAM + 4):
            self.mem[0].mem[g.REGION + off] ^= 1
            with self.assertRaises(RuntimeError):
                self.cons[0].check_code()
            self.mem[0].mem[g.REGION + off] ^= 1


def model_revision(seed=3):
    """GT3's two code units as random bytes holding the four call sites."""
    rnd = random.Random(seed)
    spans, code = [], []
    for lo, hi, _ in REV.code:
        span = bytearray(rnd.getrandbits(8) for _ in range(hi - lo))
        for a, t in REV.sites:
            if lo <= a < hi:
                struct.pack_into('<I', span, a - lo, g.jal(t))
        spans.append((lo, bytes(span)))
        code.append((lo, hi, hashlib.sha256(span).hexdigest()))
    return dataclasses.replace(REV, code=tuple(code)), spans


class WatchTests(unittest.TestCase):
    """The attach flow against model guest memory, alone and in START_NATIVE."""

    def setUp(self):
        from research.rrv.test_rrv_attach import Memory
        self.rev, self.spans = model_revision()
        p = mock.patch.dict(g.REVISIONS, {self.rev.identity: self.rev}, clear=True)
        p.start()
        self.addCleanup(p.stop)
        self.mems = {'28011': Memory(), '28012': Memory()}
        self.events, self.script, self.now = [], [], 0.0

    def clock(self):
        return self.now

    def sleep(self, d):
        self.now += max(d, 0.001)
        while self.script and self.script[0][0] <= self.now:
            self.script.pop(0)[1]()

    def boot(self, port, at, init_after=1.0, session=False):
        m = self.mems[port]

        def load():
            m.serial = 'PBPX-95503'
            for lo, span in self.spans:
                m.load(span, lo)

        def init():
            for off, word in g.PDI_MAGIC:
                struct.pack_into('<I', m.mem, self.rev.pdi + off, word)
            struct.pack_into('<I', m.mem, self.rev.go_sema, 5 if session else g.NO_SESSION)
        self.script += [(at, load), (at + init_after, init)]

    def run_unified(self, seconds):
        from research import native_attach as unified
        self.script.sort(key=lambda x: x[0])
        backend = SimpleNamespace(process_identity=lambda pid: pid)
        with mock.patch.object(unified, 'attach_backend', return_value=backend), \
             mock.patch.object(unified, 'Pine', side_effect=lambda endpoint, **kw: self.mems[endpoint]):
            unified.watch(list(self.mems), self.events.append, seconds=seconds,
                          shim_for=lambda profile: self.fail('unexpected Cobra/TC4 hook'),
                          clock=self.clock, sleep=self.sleep)
        return [e for e in self.events if isinstance(e, str)]

    def hooked(self, port, node):
        m = self.mems[port]
        self.assertEqual([m.word(a) for a, _ in self.rev.sites], [g.jal(e) for e in g.entries(self.rev)])
        self.assertEqual(m.word(g.REGION), g.MAGIC)
        self.assertEqual(m.word(g.REGION + g.H_NODE), node)
        self.assertEqual(bytes(m.mem[self.rev.status:self.rev.status + g.STATUS_BYTES]), g.status_block(node))

    def test_start_native_hooks_both_consoles_during_boot(self):
        self.boot('28011', 0.5); self.boot('28012', 1.5)
        lines = self.run_unified(5)
        self.assertIn('PORT 28011: PINE.LINK CONNECTED (CONSOLE 1, GT3 USA 1.10)', lines)
        self.assertIn('PORT 28012: PINE.LINK CONNECTED (CONSOLE 2, GT3 USA 1.10)', lines)
        self.assertTrue(any(line.startswith('LINK RUNNING.') for line in lines))
        self.hooked('28011', 0); self.hooked('28012', 1)

    def test_dedicated_watcher(self):
        from research.gt3 import gt3_attach
        self.boot('28011', 0.5); self.boot('28012', 0.5)
        self.script.sort(key=lambda x: x[0])
        gt3_attach.watch(list(self.mems), self.events.append, seconds=4,
                         pine=lambda endpoint: self.mems[endpoint], identity=lambda pid: pid,
                         clock=self.clock, sleep=self.sleep)
        self.hooked('28011', 0); self.hooked('28012', 1)

    def test_race_in_progress_waits_without_writes(self):
        self.boot('28011', 0.5, session=True)
        lines = self.run_unified(4)
        self.assertIn('PORT 28011: FINISH OR QUIT THE CURRENT i.LINK RACE TO CONNECT', lines)
        m = self.mems['28011']
        self.assertFalse(any(m.mem[g.REGION:g.REGION + g.REGION_BYTES]))
        self.assertEqual([m.word(a) for a, _ in self.rev.sites], [g.jal(t) for _, t in self.rev.sites])

    def test_changed_code_is_code_2(self):
        self.boot('28011', 0.5)
        lo, hi, _ = self.rev.code[0]
        self.script.append((0.6, lambda: self.mems['28011'].mem.__setitem__(lo + 4, 0xAA)))
        lines = self.run_unified(5)
        self.assertIn('PORT 28011: PINE.LINK CONNECT FAILED. HARD RESET GAME TO TRY AGAIN. (CODE 2)', lines)
        self.assertFalse(any(self.mems['28011'].mem[g.REGION:g.REGION + g.REGION_BYTES]))


def core_image():
    path = os.environ.get('GT3_CORE')
    if not path:
        return None
    raw = Path(path).read_bytes()
    if raw[:2] in (b'\x01\x01', b'\x00\x00') or len(raw) < 2_000_000:   # CORE.GT3 container
        _, n = struct.unpack_from('<HI', raw)
        body = zlib.decompress(raw[6:], -15)
        pos = 0
        for _ in range(2):
            k, = struct.unpack_from('<H', body, pos); pos += 2 + k
        base, size = struct.unpack_from('<II', body, pos + 8)
        return body[pos + 16:pos + 16 + size]
    return raw


class StaticTests(unittest.TestCase):
    def test_region_image(self):
        img = g.region_image(node=1)
        self.assertEqual(len(img), g.REGION_BYTES)
        self.assertEqual(struct.unpack_from('<II', img), (g.MAGIC, g.VERSION))
        self.assertEqual(struct.unpack_from('<ii', img, g.H_SEMF), (-1, -1))
        self.assertEqual(struct.unpack_from('<I', img, g.H_NODE)[0], 1)
        self.assertEqual(struct.unpack_from('<6I', img, g.H_HANDLER),
                         (HANDLER, g.REGION + g.CODE + g.DELIVER_OFFSET, REV.quit, REV.go_sema, REV.rpc_server, REV.gp))
        self.assertLessEqual(g.REGION + g.STACK + g.STACK_BYTES, g.REGION + g.REGION_BYTES)
        self.assertFalse(any(img[g.TXF:g.REGION_BYTES]))

    @unittest.skipUnless(shutil.which('clang') and shutil.which('llvm-objcopy') and shutil.which('llvm-nm'),
                         'MIPS clang toolchain not installed')
    def test_hex_matches_source(self):
        with tempfile.TemporaryDirectory() as td:
            o = Path(td) / 's.o'
            subprocess.run(['clang', '-target', 'mipsel-linux-gnu', '-march=mips3', '-mabi=32', '-mno-abicalls',
                            '-fno-pic', '-c', str(HERE / 'gt3_shim.S'), '-o', str(o)], check=True)
            subprocess.run(['llvm-objcopy', '-O', 'binary', '--only-section=.text', str(o), str(Path(td) / 's.bin')],
                           check=True)
            syms = {l.split()[2]: int(l.split()[0], 16) for l in subprocess.run(
                ['llvm-nm', str(o)], capture_output=True, text=True, check=True).stdout.splitlines() if len(l.split()) == 3}
            self.assertEqual((Path(td) / 's.bin').read_bytes(), g.shim_code())
            self.assertEqual((syms['gt3_exchange'], syms['gt3_message']), (0, 8))
            self.assertEqual(syms['handler'], g.HANDLER_OFFSET)
            self.assertEqual(syms['deliver'], g.DELIVER_OFFSET)

    @unittest.skipUnless(os.environ.get('GT3_CORE'), 'set GT3_CORE to CORE.GT3 or its decoded image')
    def test_pins_from_the_disc(self):
        img = core_image()
        word = lambda a: struct.unpack_from('<I', img, a - 0x100000)[0]
        for lo, hi, digest in REV.code:
            self.assertEqual(hashlib.sha256(img[lo - 0x100000:hi - 0x100000]).hexdigest(), digest)
        for va, target in REV.sites:
            self.assertEqual(word(va), g.jal(target), hex(va))
        # every call to pdi1394_exchange is hooked, and the message call is the PFIM fno-0 send
        calls = [0x100000 + 4 * i for i, (w,) in enumerate(struct.iter_unpack('<I', img[:len(img) // 4 * 4]))
                 if w == g.jal(REV.exchange)]
        self.assertEqual(tuple(calls), REV.exchange_sites)
        self.assertEqual(word(REV.message_site + 4), 0x8E270008)   # delay slot: lw a3, 8(s1) = rpcSendBuf
        self.assertEqual(word(REV.message_site - 0x8), 0x24080008)  # t0 = 8 bytes
        # pdi1394_init stores the two guard words and the PFWE server is the -4 handler's function
        self.assertEqual(word(0x0026E5D0), 0x2453B140)
        self.assertEqual(word(0x00100008), 0x3C020035)          # lui v0, 0x35: _gp = 0x003579F0


if __name__ == '__main__':
    unittest.main()
