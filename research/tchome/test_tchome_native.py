"""Offline tests for the native retail PS2 TC2/TC3 link (no emulator or disc needed).

The shim and router are the shared i.LINK ones (research/rrv, research/tc3
tests). These cover the pinned tables, the attach flow against model guest
memory through the dedicated and the shared (START_NATIVE) watchers, and the
failure wording. With TCHOME_ELFS set to a folder holding SLUS_202.19 and
SLUS_206.45 (any names), the pins are re-derived from the disc ELFs.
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
from research.tc3 import tc3_native
from research.tchome import tchome_attach as w
from research.tchome import tchome_native as t

ELFS = os.environ.get('TCHOME_ELFS')
REVS = {'tc2': t.TC2_US, 'tc3ps2': t.TC3_US}


class TableTests(unittest.TestCase):
    def test_revisions(self):
        for game, rev in REVS.items():
            with self.subTest(rev=rev.name):
                self.assertEqual(rev.game, game)
                self.assertEqual(len(rev.sites), 9)
                self.assertEqual([rid for _, rid in rev.sites], list(tc3_native.ORDER))
                self.assertEqual(rev.rpc, dict(tc3_native.RPC_TC3))
                self.assertEqual(rev.wake, r.WAKE_CALLS)
                lo, hi, _ = rev.code
                self.assertTrue(all(lo <= a < hi for a, _ in rev.sites))
                self.assertEqual(len(rev.started), 1)
                # The shim region sits below the ELF and above the kernel.
                self.assertLess(r.REGION + r.REGION_BYTES + r.REGION_MARGIN, 0x100000)
        self.assertEqual(set(t.TC2), {t.TC2_US.sha256})
        self.assertEqual(set(t.TC3), {t.TC3_US.sha256})

    def test_no_protocol_files(self):
        src = (Path(t.__file__).read_text() + Path(w.__file__).read_text()).lower()
        self.assertNotIn('protocol_registry', src)
        self.assertNotIn("open(", src.split('def main')[0])

    @unittest.skipUnless(ELFS, 'set TCHOME_ELFS to a folder with SLUS_202.19 and SLUS_206.45')
    def test_pinned_from_disc_elfs(self):
        seen = set()
        for path in Path(ELFS).iterdir():
            if not path.is_file():
                continue
            data = path.read_bytes()
            rev = {x.sha256: x for x in REVS.values()}.get(hashlib.sha256(data).hexdigest())
            if rev is None:
                continue
            seen.add(rev.name)
            call, sites = t.scan(data)
            self.assertEqual((call, sites), (rev.call_rpc, rev.sites))
            va, off = t.program(data)
            lo, hi, digest = rev.code
            self.assertEqual(hashlib.sha256(data[lo - va + off:hi - va + off]).hexdigest(), digest)
            # nmILsockInit stores 1 to its init word (sw v0,disp(gp)) right
            # after RPC 0x724 succeeds; gp comes from crt0 (lui/addiu a0).
            word = lambda a: struct.unpack_from('<I', data, a - va + off)[0]
            gp = ((word(0x100034) & 0xFFFF) << 16) + struct.unpack('<h', struct.pack('<H', word(0x100048) & 0xFFFF))[0]
            stores = [word(a) for a in range(rev.sites[0][0], rev.sites[0][0] + 0x24, 4) if word(a) >> 16 == 0xAF82]
            self.assertEqual(len(stores), 1, rev.name)
            disp = struct.unpack('<h', struct.pack('<H', stores[0] & 0xFFFF))[0]
            self.assertEqual(rev.started, (gp + disp,), rev.name)
        self.assertEqual(seen, {'TC2 USA', 'TC3 USA'})


def model(game, seed=7):
    """A model build: random library bytes with the nine call sites."""
    rev = REVS[game]
    lo, hi, _ = rev.code
    rnd = random.Random(seed)
    span = bytearray(rnd.getrandbits(8) for _ in range(hi - lo))
    for va, _ in rev.sites:
        struct.pack_into('<I', span, va - lo, r.jal(rev.call_rpc))
    m = r.Revision(rev.name, 'model-' + game, rev.call_rpc, rev.sites, 0,
                   (lo, hi, hashlib.sha256(span).hexdigest()), game=game, ids=rev.ids,
                   started=rev.started, state=rev.state, wake=rev.wake)
    return m, bytes(span)


class WatchTests(unittest.TestCase):
    def setUp(self):
        self.models = {g: model(g) for g in REVS}
        for game, table in (('tc2', t.TC2), ('tc3ps2', t.TC3)):
            rev = self.models[game][0]
            p = mock.patch.dict(table, {rev.sha256: rev}, clear=True)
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

    def boot(self, port, at, game='tc2', serial=None, init_after=None):
        m = self.mems[port]
        rev, span = self.models[game]

        def go():
            m.serial = serial or w.GAMES[game][2].upper()
            m.load(span, rev.code[0])
        self.script.append((at, go))
        if init_after is not None:
            self.script.append((at + init_after, lambda: struct.pack_into('<I', m.mem, rev.started[0], 1)))

    def run_dedicated(self, seconds, game='tc2'):
        self.script.sort(key=lambda x: x[0])
        w.watch(list(self.mems), self.events.append, game=game, seconds=seconds,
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

    def check_hooked(self, port, node, game='tc2'):
        m = self.mems[port]
        rev = self.models[game][0]
        for va, _ in rev.sites:
            self.assertEqual(m.word(va), r.jal(r.ENTRY))
        self.assertEqual(m.word(r.REGION), r.MAGIC)
        self.assertEqual(m.word(r.REGION + r.H_NODE), node)
        self.assertEqual(m.word(r.REGION + r.H_WAKE), r.WAKE_CALLS)
        table = {m.word(r.REGION + r.TABLE + 8 * i): m.word(r.REGION + r.TABLE + 8 * i + 4) for i in range(9)}
        self.assertEqual(table, dict(tc3_native.RPC_TC3))

    def test_dedicated_watcher_hooks_tc2_during_boot(self):
        self.boot('28011', 0.5, init_after=3); self.boot('28012', 1.0, init_after=3)
        lines = self.run_dedicated(2)
        self.assertIn('PORT 28011: PINE.LINK CONNECTED (PLAYER 1, TC2 USA)', lines)
        self.assertIn('PORT 28012: PINE.LINK CONNECTED (PLAYER 2, TC2 USA)', lines)
        self.assertIn('LINK RUNNING. CTRL+C TO STOP.', lines)
        self.check_hooked('28011', 0); self.check_hooked('28012', 1)

    def test_shared_watcher_hooks_both_games(self):
        for game, name in (('tc2', 'TC2 USA'), ('tc3ps2', 'TC3 USA')):
            with self.subTest(game=game):
                self.setUp()
                self.boot('28011', 0.5, game, init_after=3); self.boot('28012', 1.0, game, init_after=3)
                lines = self.run_unified(2)
                self.assertIn(f'PORT 28011: PINE.LINK CONNECTED (PLAYER 1, {name})', lines)
                self.assertIn(f'PORT 28012: PINE.LINK CONNECTED (PLAYER 2, {name})', lines)
                self.assertIn('LINK RUNNING. CTRL+C TO STOP.', lines)
                self.check_hooked('28011', 0, game); self.check_hooked('28012', 1, game)

    def test_started_too_late_is_refused_without_writes(self):
        rev, span = self.models['tc2']
        m = self.mems['28011']
        m.serial = 'SLUS-20219'; m.load(span, rev.code[0])
        struct.pack_into('<I', m.mem, rev.started[0], 1)
        lines = self.run_unified(5)
        self.assertIn('PORT 28011: PINE.LINK CONNECT FAILED. HARD RESET GAME TO TRY AGAIN. (CODE 1)', lines)
        self.assertFalse(any(m.mem[r.REGION:r.REGION + r.REGION_BYTES]))
        for va, _ in rev.sites:
            self.assertEqual(m.word(va), r.jal(rev.call_rpc))

    def test_tc2_and_tc3_are_not_mixed(self):
        self.boot('28011', 0.5, 'tc2', init_after=3); self.boot('28012', 1.0, 'tc3ps2', init_after=3)
        lines = self.run_unified(2)
        self.assertIn('PORT 28011: PINE.LINK CONNECTED (PLAYER 1, TC2 USA)', lines)
        self.assertFalse(any('PLAYER 2' in line for line in lines))
        self.assertFalse(any(self.mems['28012'].mem[r.REGION:r.REGION + r.REGION_BYTES]))

    def test_detect(self):
        rev, span = self.models['tc3ps2']
        m = self.mems['28011']
        m.load(span, rev.code[0])
        self.assertEqual(w.detect(m), 'tc3ps2')
        self.assertIsNone(w.detect(self.mems['28012']))


class LauncherTests(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[2]

    def test_start_native_and_module(self):
        import subprocess, sys
        text = (self.ROOT / 'START_NATIVE.cmd').read_bytes()
        self.assertNotIn(b'\n', text.replace(b'\r\n', b''))
        self.assertIn(b'Time Crisis II', text)
        out = subprocess.run([sys.executable, '-m', 'research.tchome.tchome_attach', '--help'], cwd=self.ROOT,
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn('--slots', out.stdout)


if __name__ == '__main__':
    unittest.main()
