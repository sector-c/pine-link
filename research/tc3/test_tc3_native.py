"""Offline tests for the native TC3 arcade link (no emulator or game files needed).

The shim's TC3 parts (batched send, wake without BIOS alarms) run in Unicorn
with the RRV test's BIOS model. The attach flow runs against model guest
memory through the dedicated TC3 watcher and START_NATIVE's shared watcher.
With TC3_ELFS set to a folder holding the original TC3LOAD files (any names),
the pinned call sites and library hashes are re-derived from them.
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
from research.rrv import test_rrv_native as shim_test
from research.rrv.test_rrv_attach import Memory
from research.tc3 import tc3_attach as w
from research.tc3 import tc3_native as t

ELFS = os.environ.get('TC3_ELFS')
OP = {op: rid for rid, op in t.RPC_TC3}


class Machine(shim_test.Machine):
    """The RRV test machine with TC3's RPC table and wake mode."""

    def __init__(self, wake=r.WAKE_CALLS):
        super().__init__()
        self.u.mem_write(r.REGION, r.region_image(dict(t.RPC_TC3), wake=wake))

    def syscall(self, u, intno, _):
        nr = self.reg(3) & shim_test.MASK
        nr = nr - (1 << 32) if nr & 0x80000000 else nr
        if nr == 0x42:
            assert self.reg(4) & shim_test.MASK == 9
            self.events.append('signal')
            self.reg(2, 0)
            return
        super().syscall(u, intno, _)

    def connect(self, sock, eui, port=0x3412):
        assert self.call(OP[r.CONNECT], struct.pack('<II', sock, 16) + shim_test.addr(port, eui)) == 0


def sendn(sock, data, size, count):
    return struct.pack('<IIII', sock, 0, size, count) + data


@unittest.skipIf(shim_test.uc is None, 'unicorn not installed')
class ShimTests(unittest.TestCase):
    PEER = bytes.fromhex('02504c4b00000002')

    def setUp(self):
        self.m = Machine()
        for _ in range(3):
            self.m.call(OP[r.SOCKET], struct.pack('<III', 0x3C, 2, 0))
        self.m.connect(1, self.PEER)

    def test_batched_send_queues_each_datagram_to_the_connected_peer(self):
        recs = [bytes([0, i, 0]) + bytes([i + 1]) * 0x1E9 for i in range(3)]
        self.assertEqual(self.m.call(OP[r.SENDN], sendn(1, b''.join(recs), 0x1EC, 3), mode=1), 0)
        self.assertEqual(self.m.h(r.H_SEND_HEAD), 3)
        self.assertEqual(self.m.h(r.H_SENDS), 3)
        for i, rec in enumerate(recs):
            slot = r.REGION + r.TX + i * r.SLOT
            n, sock = struct.unpack('<II', self.m.u.mem_read(slot, 8))
            self.assertEqual((n, sock), (0x1EC, 1))
            self.assertEqual(bytes(self.m.u.mem_read(slot + 8, 12)), shim_test.addr(0x3412, self.PEER)[:12])
            self.assertEqual(bytes(self.m.u.mem_read(slot + 0x20, n)), rec)
        # The wrapper reads the result at +4 next frame and wants the length.
        self.assertEqual(struct.unpack_from('<II', self.m.reply(8)), (1, 0x1EC))

    def test_full_ring_drops_the_rest(self):
        self.m.w(r.REGION + r.H_SEND_HEAD, 14)
        self.m.w(r.REGION + r.H_SEND_TAIL, 0)
        self.assertEqual(self.m.call(OP[r.SENDN], sendn(1, bytes(3 * 0x1EC), 0x1EC, 3)), 0)
        self.assertEqual(self.m.h(r.H_SEND_HEAD), 16)
        self.assertEqual(self.m.h(r.H_DROPS), 1)
        self.assertEqual(self.m.h(r.H_FAULT), 0)

    def test_bad_batches_fault(self):
        for req, code in ((sendn(1, b'', 0x1ED, 1), 4), (sendn(1, b'', 0x10, 17), 7), (sendn(9, b'', 4, 1), 3)):
            with self.subTest(code=code):
                m = Machine()
                self.assertEqual(m.call(OP[r.SENDN], req), -1)
                self.assertEqual(m.h(r.H_FAULT), code)

    def test_receiver_waits_without_alarms(self):
        def on_wait(m):
            # Meanwhile the main thread's call signalled: a datagram is there.
            if m.events.count('wait') == 1:
                m.push(b'\x00\x00' + bytes(0x1EA), source=b'\x10\x3c\x12\x34' + self.PEER)
        self.m.on_wait = on_wait
        self.assertEqual(self.m.call(OP[r.RECVFROM], struct.pack('<II', 0, 0x1EC), rsize=0x200), 0)
        self.assertEqual(self.m.events, ['create', 'wait'])   # no SetAlarm in wake mode 1
        self.assertEqual(struct.unpack_from('<I', self.m.reply(0x14), 0x10)[0], 0x1EC)
        self.assertEqual(self.m.reply(0x10)[8:16], self.PEER)   # TC3 connects to this address

    def test_non_receive_call_signals_only_when_a_datagram_waits(self):
        self.m.w(r.REGION + r.H_SEMA, 9)
        self.m.call(OP[r.NODE], rsize=0x10)
        self.assertNotIn('signal', self.m.events)
        self.m.push(b'x')
        self.m.call(OP[r.NODE], rsize=0x10)
        self.assertEqual(self.m.events.count('signal'), 1)
        self.assertEqual(self.m.h(r.H_RECV_TAIL), 0)   # the main thread never takes it

    def test_alarm_mode_is_unchanged(self):
        m = Machine(wake=r.WAKE_ALARM)
        m.w(r.REGION + r.H_SEMA, 9)
        m.push(b'x')
        m.call(OP[r.NODE], rsize=0x10)
        self.assertNotIn('signal', m.events)

    def test_node_word_is_the_cabinet_index(self):
        self.m.w(r.REGION + r.H_NODE, 1)
        self.assertEqual(self.m.call(OP[r.NODE], rsize=0x10, mode=1), 0)
        self.assertEqual(struct.unpack_from('<I', self.m.reply(4))[0], 1)


class TableTests(unittest.TestCase):
    def test_revisions(self):
        self.assertEqual(sorted(rev.name for rev in t.REVISIONS.values()), ['TC3 EX', 'TC3 JP', 'TC3 US'])
        for rev in t.REVISIONS.values():
            self.assertEqual(rev.game, 'tc3')
            self.assertEqual(rev.wake, r.WAKE_CALLS)
            self.assertEqual(len(rev.sites), 9)
            lo, hi, _ = rev.code
            self.assertTrue(all(lo <= va < hi for va, _ in rev.sites))
            self.assertEqual({rid for _, rid in rev.sites}, set(dict(t.RPC_TC3)))
        # Distinct from RRV: neither table recognises the other's code.
        self.assertFalse(set(t.REVISIONS) & set(r.REVISIONS))

    def test_region_image_carries_the_tc3_table_and_wake_mode(self):
        rev = next(iter(t.REVISIONS.values()))
        img = r.region_image(rev.rpc, node=1, wake=rev.wake)
        table = {struct.unpack_from('<I', img, r.TABLE + 8 * i)[0]: struct.unpack_from('<I', img, r.TABLE + 8 * i + 4)[0]
                 for i in range(15) if struct.unpack_from('<I', img, r.TABLE + 8 * i)[0]}
        self.assertEqual(table, dict(t.RPC_TC3))
        self.assertEqual(struct.unpack_from('<I', img, r.H_WAKE)[0], r.WAKE_CALLS)
        self.assertEqual(struct.unpack_from('<I', r.region_image(), r.H_WAKE)[0], r.WAKE_ALARM)

    def test_adoption_rejects_wrong_wake_mode_handler_or_rpc_table(self):
        rev = next(iter(t.REVISIONS.values()))
        for offset in (r.H_WAKE, r.H_HANDLER, r.TABLE, r.TABLE + 8 * len(rev.rpc)):
            with self.subTest(offset=offset):
                m = Memory()
                image = r.region_image(rev.rpc, node=1, wake=rev.wake)
                m.load(image, r.REGION)
                cab = r.Cabinet(m, 1, image)
                cab.attach()
                m.mem[r.REGION + offset] ^= 1
                with self.assertRaisesRegex(RuntimeError, 'shim configuration changed'):
                    cab.attach()

    @unittest.skipUnless(ELFS, 'set TC3_ELFS to a folder with the original TC3LOAD files')
    def test_pinned_from_original_files(self):
        seen = set()
        for f in Path(ELFS).iterdir():
            data = f.read_bytes()
            rev = t.REVISIONS.get(hashlib.sha256(data).hexdigest())
            if rev is None:
                continue
            seen.add(rev.name)
            self.assertEqual(t.scan(data), (rev.call_rpc, rev.sites), rev.name)
            self.assertEqual(t.library_digest(data, rev), rev.code[2], rev.name)
            gp = rev.started[0] + 0x7458
            first = struct.unpack_from('<I', data, rev.code[0] + 0x10 - t.ELF_DELTA)[0]
            self.assertEqual(first, 0x8F828BA8, rev.name)   # lw v0,-0x7458(gp): the init word
            self.assertTrue(0x370000 < gp < 0x390000)
        self.assertEqual(seen, {'TC3 JP', 'TC3 EX', 'TC3 US'})


def model_tc3(seed=7):
    """A model TC3 build: random library bytes with the nine call sites."""
    rev = t.REVISIONS['b025691a8bd275553a4a834daba5fa2af22dd37fddc64bb684f31f963f2dc7c7']
    lo, hi, _ = rev.code
    rnd = random.Random(seed)
    span = bytearray(rnd.getrandbits(8) for _ in range(hi - lo))
    for va, _ in rev.sites:
        struct.pack_into('<I', span, va - lo, r.jal(rev.call_rpc))
    model = r.Revision('TC3 EX', 'model-tc3', rev.call_rpc, rev.sites, 0,
                       (lo, hi, hashlib.sha256(span).hexdigest()), game='tc3', ids=rev.ids,
                       started=rev.started, state=rev.state, wake=rev.wake)
    return model, bytes(span)


class WatchTests(unittest.TestCase):
    def setUp(self):
        self.rev, self.span = model_tc3()
        self.table = mock.patch.dict(t.REVISIONS, {self.rev.sha256: self.rev}, clear=True)
        self.table.start()
        self.addCleanup(self.table.stop)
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

    def boot(self, port, at, serial='nm00012', init_after=None):
        m = self.mems[port]

        def go():
            m.serial = serial
            m.load(self.span, self.rev.code[0])
        self.script.append((at, go))
        if init_after is not None:
            # The game's nmILsockInit sets its init word ~10 s after loading.
            self.script.append((at + init_after, lambda: struct.pack_into('<I', m.mem, self.rev.started[0], 1)))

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
        self.assertEqual(m.word(r.REGION + r.H_WAKE), r.WAKE_CALLS)
        table = {m.word(r.REGION + r.TABLE + 8 * i): m.word(r.REGION + r.TABLE + 8 * i + 4) for i in range(9)}
        self.assertEqual(table, dict(t.RPC_TC3))

    def test_dedicated_watcher_hooks_both_during_boot(self):
        self.boot('28011', 0.5, init_after=10); self.boot('28012', 1.0, serial='boot.elf', init_after=10)
        lines = self.run_dedicated(4)
        self.assertIn('PORT 28011: PINE.LINK CONNECTED (PLAYER 1, TC3 EX)', lines)
        self.assertIn('PORT 28012: PINE.LINK CONNECTED (PLAYER 2, TC3 EX)', lines)
        self.assertIn('LINK RUNNING. CTRL+C TO STOP.', lines)
        self.check_hooked('28011', 0); self.check_hooked('28012', 1)

    def test_shared_watcher_hooks_tc3(self):
        self.boot('28011', 0.5, init_after=10); self.boot('28012', 1.0, init_after=10)
        lines = self.run_unified(4)
        self.assertIn('PORT 28011: PINE.LINK CONNECTED (PLAYER 1, TC3 EX)', lines)
        self.assertIn('PORT 28012: PINE.LINK CONNECTED (PLAYER 2, TC3 EX)', lines)
        self.assertIn('LINK RUNNING. CTRL+C TO STOP.', lines)
        self.check_hooked('28011', 0); self.check_hooked('28012', 1)

    def test_loader_without_game_id_is_found_by_code(self):
        self.boot('28011', 0.5, serial='boot.elf'); self.boot('28012', 0.5, serial='boot.elf')
        lines = self.run_unified(4)
        self.assertIn('PORT 28011: PINE.LINK CONNECTED (PLAYER 1, TC3 EX)', lines)

    def test_started_too_late_is_refused_without_writes(self):
        m = self.mems['28011']
        m.serial = 'nm00012'; m.load(self.span, self.rev.code[0])
        struct.pack_into('<I', m.mem, self.rev.started[0], 1)
        lines = self.run_unified(5)
        self.assertIn('PORT 28011: PINE.LINK CONNECT FAILED. CLOSE AND RESTART GAME TO TRY AGAIN. (CODE 1)', lines)
        self.assertEqual(m.word(r.REGION), 0)
        self.assertEqual(m.word(self.rev.sites[0][0]), r.jal(self.rev.call_rpc))

    def test_stale_init_word_during_load_gets_grace(self):
        m = self.mems['28011']
        self.boot('28011', 0.5)
        self.script.append((0.4, lambda: struct.pack_into('<I', m.mem, self.rev.started[0], 0x1234)))
        self.script.append((1.5, lambda: struct.pack_into('<I', m.mem, self.rev.started[0], 0)))
        lines = self.run_dedicated(4)
        self.assertIn('PORT 28011: PINE.LINK CONNECTED (PLAYER 1, TC3 EX)', lines)

    def test_tc3_and_rrv_are_not_mixed(self):
        from research.rrv.test_rrv_attach import model_revision, MODEL_SITES
        rrv_rev, rrv_span = model_revision()
        with mock.patch.dict(r.REVISIONS, {rrv_rev.sha256: rrv_rev}, clear=True):
            self.boot('28011', 0.5, init_after=10)
            b = self.mems['28012']
            self.script.append((2.0, lambda: (setattr(b, 'serial', 'nm00001'), b.load(rrv_span))))
            lines = self.run_unified(5)
        self.assertIn('PORT 28011: PINE.LINK CONNECTED (PLAYER 1, TC3 EX)', lines)
        self.assertIn('PORT 28012: DIFFERENT GAME. CLOSE AND RESTART WITH THE SAME GAME.', lines)
        self.assertEqual(b.word(r.REGION), 0)
        self.assertEqual(b.word(MODEL_SITES[0][0]), r.jal(rrv_rev.call_rpc))

    def test_link_as_hint(self):
        self.boot('28011', 0.5, init_after=10); self.boot('28012', 0.5, init_after=10)
        with mock.patch.object(t, 'settings', side_effect=lambda p, rev: (1, p is not self.mems['28011'])):
            lines = self.run_dedicated(4)
        self.assertTrue(any(l.startswith('PORT 28012: THIS CABINET IS LINK AS 1, PLAYER 2 NEEDS LINK AS 2. TICK')
                            for l in lines), lines)
        self.assertIn('PORT 28011: CABINET IS SET TO SINGLE. SET TEST MODE > OTHERS > CABINET TO LINKED.', lines)
        self.assertEqual(sum('LINK AS' in l for l in lines), 1)

    def test_settings_reader(self):
        m = Memory()
        rev = self.rev
        base = 0x01000000
        struct.pack_into('<IIII', m.mem, t.IO_BOARD + 0x2B00, base, 2, 0, 0)  # EX shift
        struct.pack_into('<H', m.mem, base + 0x12, 0x80)
        self.assertEqual(t.settings(m, rev), (2, True))
        struct.pack_into('<H', m.mem, t.CABINET + 0x2B00, 1)
        struct.pack_into('<H', m.mem, base + 0x12, 0)
        self.assertEqual(t.settings(m, rev), (1, False))
        struct.pack_into('<I', m.mem, t.IO_TYPE + 0x2B00, 0)
        self.assertIsNone(t.settings(m, rev))


class LauncherTests(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[2]

    def test_windows_launchers_run_the_tc3_watchers(self):
        import subprocess, sys
        for cmd, module in (('START_TC3_NATIVE.cmd', 'research.tc3.tc3_attach'),
                            ('START_NATIVE.cmd', 'research.native_attach')):
            with self.subTest(cmd=cmd):
                raw = (self.ROOT / cmd).read_bytes()
                self.assertNotIn(b'\n', raw.replace(b'\r\n', b''))   # CRLF only, for cmd.exe
                text = raw.decode('ascii')
                self.assertIn('pushd "%~dp0"', text)
                self.assertIn('py -3 -m %s %%*' % module, text)
                self.assertIn('python -m %s %%*' % module, text)
                self.assertIn('Link as 2P', text)
                out = subprocess.run([sys.executable, '-m', module, '--help'], cwd=self.ROOT,
                                     capture_output=True, text=True, timeout=60)
                self.assertEqual(out.returncode, 0, out.stderr)
                self.assertIn('--slots', out.stdout)


if __name__ == '__main__':
    unittest.main()
