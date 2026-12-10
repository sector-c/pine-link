"""Offline tests for the native Silent Scope 2 link (no emulator or disc needed).

The shim and router are the shared i.LINK ones (research/rrv tests). These
cover the pinned table, the attach flow against model guest memory through the
dedicated and the shared (START_NATIVE) watchers, re-adoption after a restart,
the router's newest-only cap and the launcher. With SS2_ELF set to SLUS_202.43
the pins are re-derived from the disc ELF.
"""
import hashlib
import os
from pathlib import Path
import random
import struct
import unittest
from unittest import mock
from types import SimpleNamespace

from research import native_attach as unified
from research.rrv import rrv_native as r
from research.rrv.test_rrv_attach import Memory
from research.ss2 import ss2_attach as w
from research.ss2 import ss2_native as sn

ELF = os.environ.get('SS2_ELF')
REV = sn.SS2_US


class TableTests(unittest.TestCase):
    def test_revision(self):
        self.assertEqual(REV.game, 'ss2')
        self.assertEqual([rid for _, rid in REV.sites], list(sn.ORDER))
        self.assertEqual(REV.rpc, r.RPC_2000)          # RRV's library IDs
        self.assertTrue(set(sn.ORDER) <= set(r.RPC_2000))
        self.assertEqual(REV.wake, r.WAKE_ALARM)
        self.assertEqual(REV.latest, 4)
        lo, hi, _ = REV.code
        self.assertTrue(all(lo <= a < hi for a, _ in REV.sites))
        self.assertEqual(REV.started_words, (0x2469BC, 0x3AD884))
        self.assertEqual(REV.state_word, 0x246990)
        self.assertEqual(set(sn.REVISIONS), {REV.sha256})
        self.assertLess(r.REGION + r.REGION_BYTES + r.REGION_MARGIN, 0x100000)
        # The other i.LINK games keep the full queue.
        from research.rrv.rrv_native import REVISIONS as RRV
        from research.tc3.tc3_native import REVISIONS as TC3
        self.assertFalse(any(x.latest for x in (*RRV.values(), *TC3.values())))

    def test_no_protocol_files(self):
        src = (Path(sn.__file__).read_text() + Path(w.__file__).read_text()).lower()
        self.assertNotIn('protocol_registry', src)
        self.assertNotIn("open(", src.split('def main')[0])

    @unittest.skipUnless(ELF, 'set SS2_ELF to SLUS_202.43 from the USA disc')
    def test_pinned_from_disc_elf(self):
        data = Path(ELF).read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), REV.sha256)
        self.assertEqual(sn.scan(data), (REV.call_rpc, REV.sites))
        self.assertEqual(sn.code_digest(data), REV.code[2])
        va, off = sn.program(data)
        word = lambda a: struct.unpack_from('<I', data, a - va + off)[0]
        s16 = lambda x: struct.unpack('<h', struct.pack('<H', x & 0xFFFF))[0]
        # crt0: lui a0,hi / addiu a0,a0,lo / move gp,a0
        self.assertEqual((word(0x100030) & 0xFFFF) << 16 | 0, 0x250000)
        self.assertEqual(((word(0x100030) & 0xFFFF) << 16) + s16(word(0x100044)), sn.GP)
        # sceILsockInit: sw v0,-0x6C34(gp) right after RPC 0xB84 returns.
        self.assertIn(0xAF8293CC, [word(a) for a in range(REV.sites[0][0], REV.sites[0][0] + 0x24, 4)])
        self.assertEqual(sn.GP + s16(0x93CC), sn.INIT_WORD)
        # Link setup stores the receive thread entry (lui v0,0x19 / addiu 0x71F0) at 0x3AD884.
        self.assertEqual([word(0x19713C), word(0x197140), word(0x197148)],
                         [0x3C020019, 0x244271F0, 0xAC22D884])
        # The receive thread's connected word is gp-0x6C60 (sw v0,-0x6C60(gp)).
        self.assertEqual(word(0x1973B0), 0xAF8293A0)
        self.assertEqual(sn.GP + s16(0x93A0), sn.CONNECTED)


def model(seed=11):
    """A model build: random link code with the nine call sites."""
    lo, hi, _ = REV.code
    rnd = random.Random(seed)
    span = bytearray(rnd.getrandbits(8) for _ in range(hi - lo))
    for va, _ in REV.sites:
        struct.pack_into('<I', span, va - lo, r.jal(REV.call_rpc))
    m = r.Revision(REV.name, 'model-ss2', REV.call_rpc, REV.sites, 0,
                   (lo, hi, hashlib.sha256(span).hexdigest()), game='ss2', ids=REV.ids,
                   started=REV.started, state=REV.state, wake=REV.wake, latest=REV.latest)
    return m, bytes(span)


class WatchTests(unittest.TestCase):
    def setUp(self):
        self.rev, self.span = model()
        p = mock.patch.dict(sn.REVISIONS, {self.rev.sha256: self.rev}, clear=True)
        p.start()
        self.addCleanup(p.stop)
        self.mems = {'28011': Memory(), '28012': Memory()}
        self.events = []
        self.now = 0.0
        self.script = []

    def clock(self):
        return self.now

    def sleep(self, d):
        self.now += max(d, 0.001)
        while self.script and self.script[0][0] <= self.now:
            self.script.pop(0)[1]()

    def boot(self, port, at, init_after=None, serial='SLUS-20243'):
        m = self.mems[port]

        def go():
            m.serial = serial
            m.load(self.span, self.rev.code[0])
        self.script.append((at, go))
        if init_after is not None:
            self.script.append((at + init_after, lambda: struct.pack_into('<I', m.mem, sn.INIT_WORD, 1)))

    def run_dedicated(self, seconds):
        self.script.sort(key=lambda x: x[0])
        w.watch(list(self.mems), self.events.append, seconds=seconds,
                pine=lambda endpoint: self.mems[endpoint], identity=lambda pid: pid,
                clock=self.clock, sleep=self.sleep)
        return [e for e in self.events if isinstance(e, str)]

    def run_unified(self, seconds):
        self.script.sort(key=lambda x: x[0])
        backend = SimpleNamespace(process_identity=lambda pid: pid)
        with mock.patch.object(unified, 'attach_backend', return_value=backend), \
             mock.patch.object(unified, 'Pine', side_effect=lambda endpoint, **kw: self.mems[endpoint]):
            unified.watch(list(self.mems), self.events.append, seconds=seconds,
                          shim_for=lambda profile: self.fail('unexpected Cobra/TC4 hook'),
                          clock=self.clock, sleep=self.sleep)
        return [e for e in self.events if isinstance(e, str)]

    def check_hooked(self, port, node):
        m = self.mems[port]
        for va, _ in self.rev.sites:
            self.assertEqual(m.word(va), r.jal(r.ENTRY))
        self.assertEqual(m.word(r.REGION), r.MAGIC)
        self.assertEqual(m.word(r.REGION + r.H_NODE), node)
        self.assertEqual(m.word(r.REGION + r.H_WAKE), r.WAKE_ALARM)
        table = {m.word(r.REGION + r.TABLE + 8 * i): m.word(r.REGION + r.TABLE + 8 * i + 4) for i in range(12)}
        self.assertEqual(table, r.RPC_2000)

    def test_dedicated_watcher_hooks_during_boot(self):
        self.boot('28011', 0.5, init_after=6); self.boot('28012', 1.0, init_after=6)
        lines = self.run_dedicated(2)
        self.assertIn('PORT 28011: PINE.LINK CONNECTED (PLAYER 1, SS2 USA)', lines)
        self.assertIn('PORT 28012: PINE.LINK CONNECTED (PLAYER 2, SS2 USA)', lines)
        self.assertIn('LINK RUNNING. CTRL+C TO STOP.', lines)
        self.check_hooked('28011', 0); self.check_hooked('28012', 1)

    def test_shared_watcher_hooks_both(self):
        self.boot('28011', 0.5, init_after=6); self.boot('28012', 1.0, init_after=6)
        lines = self.run_unified(2)
        self.assertIn('PORT 28011: PINE.LINK CONNECTED (PLAYER 1, SS2 USA)', lines)
        self.assertIn('PORT 28012: PINE.LINK CONNECTED (PLAYER 2, SS2 USA)', lines)
        self.assertIn('LINK RUNNING. CTRL+C TO STOP.', lines)
        self.check_hooked('28011', 0); self.check_hooked('28012', 1)

    def test_loader_serial_is_recognised_by_code(self):
        self.boot('28011', 0.5, serial='BOOT.ELF'); self.boot('28012', 1.0)
        lines = self.run_unified(2)
        self.assertIn('PORT 28011: PINE.LINK CONNECTED (PLAYER 1, SS2 USA)', lines)

    def test_started_too_late_is_refused_without_writes(self):
        m = self.mems['28011']
        m.serial = 'SLUS-20243'; m.load(self.span, self.rev.code[0])
        struct.pack_into('<I', m.mem, sn.THREAD_ENTRY, 0x1971F0)
        lines = self.run_unified(5)
        self.assertIn('PORT 28011: PINE.LINK CONNECT FAILED. HARD RESET GAME TO TRY AGAIN. (CODE 1)', lines)
        self.assertFalse(any(m.mem[r.REGION:r.REGION + r.REGION_BYTES]))
        for va, _ in self.rev.sites:
            self.assertEqual(m.word(va), r.jal(self.rev.call_rpc))

    def test_restart_readopts_hooked_consoles(self):
        self.boot('28011', 0.5, init_after=6); self.boot('28012', 1.0, init_after=6)
        self.run_unified(2)
        self.events.clear()
        for m in self.mems.values():
            m.pinned = False
        lines = self.run_unified(2)
        self.assertIn('PORT 28011: PINE.LINK CONNECTED (PLAYER 1, SS2 USA)', lines)
        self.assertIn('PORT 28012: PINE.LINK CONNECTED (PLAYER 2, SS2 USA)', lines)
        self.assertTrue(any(isinstance(e, dict) and e.get('event') == 'hooked' and e.get('again')
                            for e in self.events))

    def test_ss2_is_not_paired_with_another_game(self):
        from research.tchome import tchome_native as t
        self.boot('28011', 0.5, init_after=6)
        self.mems['28012'].serial = 'SLUS-20219'      # TC2 on the other port
        with mock.patch.dict(t.TC2, {}, clear=True):
            lines = self.run_unified(2)
        self.assertIn('PORT 28011: PINE.LINK CONNECTED (PLAYER 1, SS2 USA)', lines)
        self.assertFalse(any('PLAYER 2' in line for line in lines))
        self.assertFalse(any(self.mems['28012'].mem[r.REGION:r.REGION + r.REGION_BYTES]))

    def test_detect(self):
        m = self.mems['28011']
        m.load(self.span, self.rev.code[0])
        self.assertTrue(w.detect(m))
        self.assertFalse(w.detect(self.mems['28012']))


def staged(index):
    """A hooked console in model memory with socket 0 bound to SS2's port."""
    m = Memory()
    img = r.region_image(REV.rpc, node=index, wake=REV.wake)
    m.mem[r.REGION:r.REGION + len(img)] = img
    struct.pack_into('<II', m.mem, r.REGION + r.SOCKETS, 1, 0x3412)
    struct.pack_into('<II', m.mem, r.REGION + r.SOCKETS + r.SOCKET_BYTES, 1, 0)
    cab = r.Cabinet(m, index, img)
    cab.attach()
    return m, cab


def send(m, n, sock=1, port=0x3412):
    """The guest publishes n broadcast datagrams; payload word 0 is a sequence."""
    head = struct.unpack_from('<I', m.mem, r.REGION + r.H_SEND_HEAD)[0]
    for i in range(n):
        slot = r.REGION + r.TX + ((head + i) % r.SLOTS) * r.SLOT
        addr = bytes([0x10, 0x3C]) + struct.pack('<H', port) + b'\xff' * 8
        struct.pack_into('<II', m.mem, slot, 0x1EC, sock)
        m.mem[slot + 8:slot + 20] = addr
        struct.pack_into('<I', m.mem, slot + 0x20, head + i)
    struct.pack_into('<I', m.mem, r.REGION + r.H_SEND_HEAD, head + n)


def received(m):
    """Sequence numbers in the receive ring the guest has not taken yet."""
    head, tail = struct.unpack_from('<II', m.mem, r.REGION + r.H_RECV_HEAD)
    return [struct.unpack_from('<I', m.mem, r.REGION + r.RX + (i % r.SLOTS) * r.SLOT + 0x20)[0]
            for i in range(tail, head)]


class RouterCapTests(unittest.TestCase):
    def test_newest_only_when_the_receiver_falls_behind(self):
        (ma, a), (mb, b) = staged(0), staged(1)
        router = r.Router([a, b], latest=sn.LATEST)
        send(ma, 12)
        router.tick()
        # At most `latest` in the guest ring; the queue keeps the newest.
        self.assertEqual(received(mb), [8, 9, 10, 11])
        send(ma, 6)
        router.tick()
        self.assertEqual(received(mb), [8, 9, 10, 11])    # ring still full: nothing more goes in
        self.assertEqual(router.stats()['backlog'], [0, 4])
        struct.pack_into('<I', mb.mem, r.REGION + r.H_RECV_TAIL, 4)   # guest takes all four
        router.tick()
        self.assertEqual(received(mb), [14, 15, 16, 17])
        self.assertEqual(router.stats()['dropped'], [0, 10])

    def test_default_router_still_queues_everything(self):
        (ma, a), (mb, b) = staged(0), staged(1)
        router = r.Router([a, b])
        send(ma, 12)
        router.tick()
        self.assertEqual(received(mb), list(range(12)))
        self.assertEqual(router.stats()['dropped'], [0, 0])


class LauncherTests(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[2]

    def test_start_native_and_module(self):
        import subprocess, sys
        text = (self.ROOT / 'START_NATIVE.cmd').read_bytes()
        self.assertNotIn(b'\n', text.replace(b'\r\n', b''))
        self.assertIn(b'Silent Scope 2', text)
        out = subprocess.run([sys.executable, '-m', 'research.ss2.ss2_attach', '--help'], cwd=self.ROOT,
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn('--slots', out.stdout)


if __name__ == '__main__':
    unittest.main()
