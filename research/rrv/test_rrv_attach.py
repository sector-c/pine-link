"""In-memory hook and watcher for the native RRV link (no emulator needed).

A model revision stands in for RRV's code (random words with the library's
call sites), so these run without game files. With RRV_STARTS set to a folder
of original START files, the real revisions are loaded into model memory the
way the ELF loader places them and hooked the same way.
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
from arcade_profiles import EX

from research.rrv import rrv_native as r
from research.rrv import rrv_attach as w

MODEL_SITES = tuple((0x226600 + 0x40 * i, 0x80000B84 + i) for i in range(13))
MODEL_CALL = 0x310A78


def model_revision(seed=1, call=MODEL_CALL, transport=0x01F2FF60):
    rnd = random.Random(seed)
    lo, hi = r.CODE_SPAN
    span = bytearray(rnd.getrandbits(8) for _ in range(hi - lo))
    for va, _ in MODEL_SITES:
        struct.pack_into('<I', span, va - lo, r.jal(call))
    rev = r.Revision('Model Ver. %d' % seed, 'model%d' % seed, call, MODEL_SITES, transport,
                     (lo, hi, hashlib.sha256(span).hexdigest()))
    return rev, bytes(span)


class Memory:
    """Model PINE client over one emulator: guest memory plus info()."""

    def __init__(self):
        self.mem = bytearray(0x02000000)
        self.serial = ''
        self.status = 0
        self.after_write = None
        self.closed = 0
        self.pid = id(self)
        self.pinned = False

    def _a(self, a):
        assert a & r.A, hex(a)   # every read and write goes through kseg0
        return a & 0x1FFFFFFF

    def words(self, addrs):
        return tuple(struct.unpack_from('<I', self.mem, self._a(a))[0] for a in addrs)

    def block(self, a, n):
        a = self._a(a)
        return bytes(self.mem[a:a + n])

    def write_words(self, entries):
        for a, v in entries:
            struct.pack_into('<I', self.mem, self._a(a), v)
        if self.after_write:
            self.after_write(entries)

    def info(self):
        return (self.serial, '', ''), self.status

    def connection_snapshot(self): return (1, self.pid)
    def pin_connection(self, epoch): self.pinned = True
    def connection_is_pinned(self, epoch): return self.pinned

    def close(self):
        self.closed += 1
        self.pinned = False

    def load(self, span, lo=r.CODE_SPAN[0]):
        self.mem[lo:lo + len(span)] = span

    def reset(self):
        self.mem[:] = bytes(len(self.mem))

    def word(self, a):
        return struct.unpack_from('<I', self.mem, a)[0]


class Revisions:
    """Swap the revision table for model revisions during a test."""

    def __init__(self, *revs):
        self.patch = mock.patch.dict(r.REVISIONS, {rev.sha256: rev for rev in revs}, clear=True)

    def __enter__(self):
        self.patch.start()

    def __exit__(self, *exc):
        self.patch.stop()


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.rev, self.span = model_revision()
        self.other, _ = model_revision(2, call=MODEL_CALL + 0x40)
        self.tables = Revisions(self.rev, self.other)
        self.tables.__enter__()
        self.m = Memory()
        self.m.load(self.span)

    def tearDown(self):
        self.tables.__exit__()

    def test_identifies_revision_by_code(self):
        self.assertEqual(r.running_revision(self.m), (self.rev, 'original'))
        self.assertTrue(r.code_matches(self.m, self.rev))
        self.m.mem[r.CODE_SPAN[0] + 8] ^= 1  # still loading / not this build
        self.assertFalse(r.code_matches(self.m, self.rev))
        self.assertEqual(r.running_revision(Memory()), (None, None))

    def test_install_hooks_sites_and_region(self):
        cab = r.install_running(self.m, self.rev, 1)
        for va, _ in MODEL_SITES:
            self.assertEqual(self.m.word(va), r.jal(r.ENTRY))
        image = r.region_image(node=1)
        self.assertEqual(bytes(self.m.mem[r.REGION:r.REGION + len(image)]), image)
        self.assertEqual(cab.index, 1)
        self.assertEqual(self.m.word(r.REGION + r.H_NODE), 1)
        self.assertTrue(r.still_hooked(self.m, self.rev))
        self.assertEqual(r.running_revision(self.m), (self.rev, 'hooked'))

    def test_refuses_nonzero_region_or_margin(self):
        for offset in (0x2000, -4, r.REGION_BYTES):
            with self.subTest(offset=offset):
                self.m.mem[r.REGION + offset] = 0xaa
                with self.assertRaises(r.AttachFailed) as e:
                    r.install_running(self.m, self.rev, 0)
                self.assertEqual(e.exception.code, 3)
                self.assertEqual(self.m.word(MODEL_SITES[0][0]), r.jal(MODEL_CALL))
                self.assertEqual(self.m.mem[r.REGION + offset], 0xaa)
                self.m.mem[r.REGION + offset] = 0

    def test_magic_written_last(self):
        order = []
        self.m.after_write = lambda entries: order.extend(a for a, _ in entries)
        r.install_running(self.m, self.rev, 0)
        order = order[:order.index(r.A + MODEL_SITES[0][0])]   # before the sites change
        region = [a for a in order if r.A + r.REGION <= a < r.A + r.REGION + r.REGION_BYTES]
        self.assertEqual(region[-1], r.A + r.REGION)

    def test_too_late_leaves_game_alone(self):
        struct.pack_into('<I', self.m.mem, self.rev.transport + r.INIT_MARK, 0x120)
        with self.assertRaises(r.AttachFailed) as e:
            r.install_running(self.m, self.rev, 0)
        self.assertEqual(e.exception.code, 1)
        self.assertEqual(self.m.word(MODEL_SITES[0][0]), r.jal(MODEL_CALL))
        self.assertEqual(self.m.word(r.REGION), 0)

    def test_link_starting_during_hook_fails(self):
        def init_runs(entries):
            if any(a == r.A + MODEL_SITES[0][0] for a, _ in entries):
                struct.pack_into('<I', self.m.mem, self.rev.transport + r.THREAD_ENTRY, 0x227590)
        self.m.after_write = init_runs
        with self.assertRaises(r.AttachFailed) as e:
            r.install_running(self.m, self.rev, 0)
        self.assertEqual(e.exception.code, 1)

    def test_region_that_does_not_read_back(self):
        def eat(entries):
            struct.pack_into('<I', self.m.mem, r.REGION + r.CODE, 0)
        self.m.after_write = eat
        with self.assertRaises(r.AttachFailed) as e:
            r.install_running(self.m, self.rev, 0)
        self.assertEqual(e.exception.code, 3)
        self.assertEqual(self.m.word(MODEL_SITES[0][0]), r.jal(MODEL_CALL))

    def test_code_changed_during_region_write_refuses_hook(self):
        def corrupt(entries):
            self.m.mem[r.CODE_SPAN[0] + 8] ^= 1
            self.m.after_write = None
        self.m.after_write = corrupt
        with self.assertRaises(r.AttachFailed) as e:
            r.install_running(self.m, self.rev, 0)
        self.assertEqual(e.exception.code, 2)
        self.assertEqual(self.m.word(MODEL_SITES[0][0]), r.jal(MODEL_CALL))

    def test_lease_lost_during_region_write_refuses_hook(self):
        valid = [True]
        def check():
            if not valid[0]: raise r.AttachFailed(2, 'lease changed')
        self.m.after_write = lambda entries: valid.__setitem__(0, False)
        with self.assertRaises(r.AttachFailed) as e:
            r.install_running(self.m, self.rev, 0, check=check)
        self.assertEqual(e.exception.code, 2)
        self.assertEqual(self.m.word(MODEL_SITES[0][0]), r.jal(MODEL_CALL))

    def test_hooked_code_check_tells_revisions_apart(self):
        r.install_running(self.m, self.rev, 0)
        self.assertTrue(r.hooked_code_matches(self.m, self.rev))
        self.assertFalse(r.hooked_code_matches(self.m, self.other))


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += max(s, 0.001)


class WatchTests(unittest.TestCase):
    """The watcher end to end over two model emulators."""

    READY = 'PINE.LINK READY. START BOTH EMULATORS AND RIDGE RACER V. PORTS: 28011, 28012'

    def setUp(self):
        self.rev, self.span = model_revision()
        self.tables = Revisions(self.rev)
        self.tables.__enter__()
        self.mems = {'28011': Memory(), '28012': Memory()}
        self.clock = Clock()
        self.events = []
        self.script = []   # (time, action)

    def tearDown(self):
        self.tables.__exit__()

    def sleep(self, s):
        self.clock.sleep(s)
        while self.script and self.script[0][0] <= self.clock.t:
            self.script.pop(0)[1]()

    def run_watch(self, seconds):
        self.script.sort(key=lambda x: x[0])
        w.watch(list(self.mems), self.events.append, seconds=seconds, pine=self.mems.__getitem__,
                identity=lambda pid: pid, clock=self.clock, sleep=self.sleep)
        return [e for e in self.events if isinstance(e, str)]

    def boot(self, port, at, init_after=7.0, serial='NM00001'):
        m = self.mems[port]

        def start():
            m.serial = serial

        def code():
            m.load(self.span)

        def init():
            struct.pack_into('<I', m.mem, self.rev.transport + r.INIT_MARK, 0x120)
        self.script += [(at, start), (at + 1.5, code), (at + 1.5 + init_after, init)]
        self.script.sort(key=lambda x: x[0])

    def test_hooks_both_as_they_boot_and_links(self):
        self.boot('28011', 1.0)
        self.boot('28012', 4.0, serial='boot.elf')   # whatever the emulator reports
        lines = self.run_watch(15)
        self.assertEqual(lines[0], self.READY)
        self.assertIn('PORT 28011: PINE.LINK CONNECTED (PLAYER 1, MODEL VER. 1)', lines)
        self.assertIn('PORT 28012: PINE.LINK CONNECTED (PLAYER 2, MODEL VER. 1)', lines)
        self.assertIn('LINK RUNNING. CTRL+C TO STOP.', lines)
        self.assertLess(lines.index('PORT 28011: PINE.LINK CONNECTED (PLAYER 1, MODEL VER. 1)'),
                        lines.index('LINK RUNNING. CTRL+C TO STOP.'))
        for i, m in enumerate(self.mems.values()):
            self.assertEqual(m.word(r.REGION + r.H_NODE), i)
            self.assertEqual(m.word(MODEL_SITES[0][0]), r.jal(r.ENTRY))

    def test_routes_between_hooked_games(self):
        self.boot('28011', 0.0)
        self.boot('28012', 0.0)
        a, b = self.mems.values()

        def traffic():
            for m in (a, b):
                base = r.REGION + r.SOCKETS + 2 * r.SOCKET_BYTES
                struct.pack_into('<II', m.mem, base, 1, 0x6507)
            slot = r.REGION + r.TX
            body = struct.pack('<II', 4, 0) + struct.pack('<BBH', 0x10, 0x3C, 0x6507) + b'\xff' * 8 + bytes(12) + b'ping'
            a.mem[slot:slot + len(body)] = body
            struct.pack_into('<I', a.mem, r.REGION + r.H_SEND_HEAD, 1)
        self.script.append((5.0, traffic))
        self.run_watch(6)
        self.assertEqual(b.word(r.REGION + r.H_RECV_HEAD), 1)
        slot = r.REGION + r.RX
        self.assertEqual(bytes(b.mem[slot + 0x20:slot + 0x24]), b'ping')
        self.assertEqual(bytes(b.mem[slot + 12:slot + 20]), r.sockaddr_label(0))

    def test_started_too_late_then_hard_reset(self):
        m = self.mems['28011']
        m.serial = 'NM00001'
        m.load(self.span)
        struct.pack_into('<I', m.mem, self.rev.transport + r.THREAD_ENTRY, 0x227590)
        self.script.append((3.0, m.reset))       # hard reset clears memory
        self.boot('28011', 3.5)
        lines = self.run_watch(10)
        self.assertIn('PORT 28011: PINE.LINK CONNECT FAILED. CLOSE AND RESTART GAME TO TRY AGAIN. (CODE 1)', lines)
        self.assertIn('PORT 28011: PINE.LINK CONNECTED (PLAYER 1, MODEL VER. 1)', lines)
        self.assertEqual(m.word(MODEL_SITES[0][0]), r.jal(r.ENTRY))

    def test_reset_game_reconnects_other_keeps_running(self):
        self.boot('28011', 0.0)
        self.boot('28012', 0.0)
        b = self.mems['28012']
        self.script.append((6.0, b.reset))
        self.boot('28012', 6.5)
        self.script.sort(key=lambda x: x[0])
        lines = self.run_watch(12)
        self.assertIn('PORT 28012: GAME RESET OR CLOSED. IT RECONNECTS WHEN IT BOOTS AGAIN.', lines)
        self.assertEqual(lines.count('PORT 28012: PINE.LINK CONNECTED (PLAYER 2, MODEL VER. 1)'), 2)
        self.assertEqual(lines.count('LINK RUNNING. CTRL+C TO STOP.'), 2)
        self.assertNotIn('PORT 28011: GAME RESET OR CLOSED. IT RECONNECTS WHEN IT BOOTS AGAIN.', lines)

    def test_restarted_pine_link_picks_up_hooked_games(self):
        for m in self.mems.values():
            m.serial = 'NM00001'
            m.load(self.span)
            r.install_running(m, self.rev, list(self.mems.values()).index(m))
            struct.pack_into('<I', m.mem, self.rev.transport + r.THREAD_ENTRY, 0x227590)
        lines = self.run_watch(3)
        self.assertIn('LINK RUNNING. CTRL+C TO STOP.', lines)
        self.assertEqual([m.word(r.REGION + r.H_NODE) for m in self.mems.values()], [0, 1])

    def test_mixed_revision_refused_before_hook(self):
        other, span = model_revision(2, call=MODEL_CALL + 0x40)
        m = self.mems['28012']; m.serial = 'NM00001'; m.load(span)
        with Revisions(self.rev, other):
            slot = w.Slot('28012', 1, self.events.append, self.mems.__getitem__, lambda pid: pid)
            slot.step(expected=self.rev)
        self.assertIn('DIFFERENT RRV VERSION', self.events[-1])
        self.assertEqual(m.word(r.REGION), 0)

    def test_wrong_existing_node_refused(self):
        m = self.mems['28012']; m.serial = 'NM00001'; m.load(self.span)
        r.install_running(m, self.rev, 0)
        slot = w.Slot('28012', 1, self.events.append, self.mems.__getitem__, lambda pid: pid)
        slot.step()
        self.assertEqual(slot.state, 'failed')
        self.assertEqual(m.word(r.REGION + r.H_NODE), 0)

    def test_non_rrv_game_waits(self):
        self.mems['28011'].serial = 'SLUS_123.45'
        lines = self.run_watch(3)
        self.assertIn('PORT 28011: GAME BOOTING, WAITING FOR RRV', lines)
        self.assertIn('PORT 28012: EMULATOR FOUND, WAITING FOR GAME', lines)


class UnifiedWatchTests(WatchTests):
    """The same live-memory model through START_NATIVE's shared watcher."""

    READY = 'PINE.LINK READY. START BOTH EMULATORS AND THEIR GAMES. PORTS: 28011, 28012'

    def run_watch(self, seconds):
        self.script.sort(key=lambda x: x[0])
        backend = SimpleNamespace(process_identity=lambda pid: pid)
        with mock.patch.object(unified, 'attach_backend', return_value=backend), \
             mock.patch.object(unified, 'Pine', side_effect=lambda endpoint, **kw: self.mems[endpoint]):
            unified.watch(list(self.mems), self.events.append, seconds=seconds,
                          shim_for=lambda profile: self.fail('unexpected non-RRV hook'),
                          clock=self.clock, sleep=self.sleep)
        return [e for e in self.events if isinstance(e, str)]

    def test_non_rrv_game_waits(self):
        self.mems['28011'].serial = 'SLUS_123.45'
        lines = self.run_watch(3)
        self.assertIn('PORT 28011: UNSUPPORTED GAME OR VERSION.', lines)
        self.assertIn('PORT 28012: EMULATOR FOUND, WAITING FOR GAME', lines)

    def test_mixed_game_refused_while_rrv_is_served(self):
        self.boot('28011', 0.0)
        b = self.mems['28012']
        self.script.append((4.0, lambda: setattr(b, 'serial', 'nm00032')))
        lines = self.run_watch(7)
        self.assertIn('PORT 28011: PINE.LINK CONNECTED (PLAYER 1, MODEL VER. 1)', lines)
        self.assertIn('PORT 28012: DIFFERENT GAME. CLOSE AND RESTART WITH THE SAME GAME.', lines)
        self.assertEqual(b.word(r.REGION), 0)
        self.assertNotIn('LINK RUNNING. CTRL+C TO STOP.', lines)

    def test_rrv_refused_before_writes_when_cobra_or_tc4_active(self):
        m = self.mems['28012']; m.serial = 'boot.elf'; m.load(self.span)
        backend = SimpleNamespace(process_identity=lambda pid: pid)
        for expected in (EX, 'tc4'):
            with self.subTest(expected=expected), mock.patch.object(unified, 'Pine', return_value=m):
                slot = unified.Slot('28012', 1, self.events.append, backend)
                slot.step(lambda profile: self.fail('must not build shim'), clock=self.clock, expected=expected)
                self.assertIn('DIFFERENT GAME', self.events[-1]); self.assertEqual(m.word(r.REGION), 0)
                self.assertEqual(m.word(MODEL_SITES[0][0]), r.jal(self.rev.call_rpc))
                slot.drop()

    def test_both_rrv_cabinets_close_then_discovery_resumes(self):
        self.boot('28011', 0.0, init_after=2.0); self.boot('28012', 0.0, init_after=2.0)
        def close_both():
            for m in self.mems.values():
                m.serial = ''; m.reset()
        self.script.append((5.0, close_both))
        self.script.append((7.0, lambda: setattr(self.mems['28011'], 'serial', 'SLUS_123.45')))
        lines = self.run_watch(9)
        self.assertIn('LINK RUNNING. CTRL+C TO STOP.', lines)
        self.assertIn('PORT 28011: UNSUPPORTED GAME OR VERSION.', lines)
        self.assertTrue(all(not m.pinned for m in self.mems.values()))

    def test_both_rrv_cabinets_close_then_rrv_restarts(self):
        self.boot('28011', 0.0, init_after=2.0); self.boot('28012', 0.0, init_after=2.0)
        def close_both():
            for m in self.mems.values():
                m.serial = ''; m.reset()
        self.script.append((5.0, close_both))
        self.boot('28012', 7.0, serial='boot.elf'); self.boot('28011', 8.0)
        lines = self.run_watch(12)
        self.assertEqual(lines.count('LINK RUNNING. CTRL+C TO STOP.'), 2)
        self.assertTrue(all(not m.pinned for m in self.mems.values()))

    def test_rrv_to_tc4_dispatch_after_both_close(self):
        self.boot('28011', 0.0, init_after=2.0); self.boot('28012', 0.0, init_after=2.0)
        def close_both():
            for m in self.mems.values():
                m.serial = ''; m.reset()
        def start_tc4():
            for m in self.mems.values(): m.serial = 'nm00032'
        self.script += [(5.0, close_both), (7.0, start_tc4)]
        self.script.sort(key=lambda x: x[0])
        backend = SimpleNamespace(process_identity=lambda pid: pid)
        def hook(slot, shim):
            slot.peer = SimpleNamespace(role=slot.role, p=slot.client)
            slot.state = 'hooked'
            return unified.SLOW
        with mock.patch.object(unified, 'attach_backend', return_value=backend), \
             mock.patch.object(unified, 'Pine', side_effect=lambda endpoint, **kw: self.mems[endpoint]), \
             mock.patch.object(unified.tc4, 'loaded', return_value=True), \
             mock.patch.object(unified.tc4, 'original', return_value=True), \
             mock.patch.object(unified.Slot, 'hook_tc4', hook), \
             mock.patch('research.tc4.live_rpc_handoff.run') as run:
            unified.watch(list(self.mems), self.events.append, seconds=10,
                          shim_for=lambda profile: b'tc4', clock=self.clock, sleep=self.sleep)
        run.assert_called_once()
        self.assertEqual([p.role for p in run.call_args.args[0]], [0, 1])

    def test_router_admission_reuses_single_connection_per_port(self):
        self.boot('28011', 0.0); self.boot('28012', 2.0)
        self.script.sort(key=lambda x: x[0])
        backend = SimpleNamespace(process_identity=lambda pid: pid)
        with mock.patch.object(unified, 'attach_backend', return_value=backend), \
             mock.patch.object(unified, 'Pine', side_effect=lambda endpoint, **kw: self.mems[endpoint]) as pine:
            unified.watch(list(self.mems), self.events.append, seconds=6,
                          shim_for=lambda profile: self.fail('unexpected non-RRV hook'),
                          clock=self.clock, sleep=self.sleep)
        self.assertEqual([c.args[0] for c in pine.call_args_list], ['28011', '28012'])
        self.assertEqual([m.closed for m in self.mems.values()], [1, 1])

    def test_unknown_loader_serial_is_identified_by_pinned_code(self):
        self.boot('28011', 0.0, serial='loader'); self.boot('28012', 0.0, serial='loader')
        lines = self.run_watch(6)
        self.assertIn('LINK RUNNING. CTRL+C TO STOP.', lines)



STARTS = os.environ.get('RRV_STARTS')


@unittest.skipUnless(STARTS, 'set RRV_STARTS to a folder with original START files')
class RealStartTests(unittest.TestCase):
    def test_each_revision_is_found_in_memory_and_hooked(self):
        seen = set()
        for f in Path(STARTS).iterdir():
            data = f.read_bytes()
            rev = r.REVISIONS.get(hashlib.sha256(data).hexdigest())
            if rev is None:
                continue
            seen.add(rev.name)
            m = Memory()
            off, va, filesz = struct.unpack_from('<III', data, 0x34 + 4)[:2] + (struct.unpack_from('<I', data, 0x34 + 16)[0],)
            m.mem[va:va + filesz] = data[off:off + filesz]   # what the ELF loader leaves
            self.assertEqual(r.running_revision(m), (rev, 'original'), rev.name)
            self.assertTrue(r.code_matches(m, rev))
            r.install_running(m, rev, 0)
            self.assertEqual(r.running_revision(m), (rev, 'hooked'), rev.name)
        self.assertEqual(len(seen), 4)


if __name__ == '__main__':
    unittest.main()
