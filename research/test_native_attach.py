"""Attach flow (research.native_attach): hook Cobra while it boots, no pause.

Offline: a model PINE client with word memory. The real original routine is
not in the repository, so its pinned hash is pointed at a stand-in.
"""
import hashlib
import struct
import unittest
from unittest import mock
from types import SimpleNamespace

from arcade_profiles import EX, JP
from research import cobra_runtime_trial as T
from research import native_attach as N
from research.cobra_native_windows import compiled
from research.tc4 import attach as TC4
from research.tc4 import fileless_entry as TF
from research.tc4 import live_rpc_handoff as L
from research.tc4.automatic_windows import qualified_shim
from research.tc4.rpc_wrapper_replay import pack
from research.tc4.socket_provider import IPS, PORT, SIZE
from research.tc4.stage_rpc_handoff import ENTRY

FAKE = bytes(range(256))*2+bytes(112)       # 624 bytes standing in for the original
CTX = T.A+0xc73080+EX.data_delta             # first tx context word (EX)


class Client:
    def __init__(self):
        self.mem = {}; self.serial = 'nm00021'; self.status = 0; self.writes = 0
    def info(self): return ((self.serial, '00000000', ''), self.status)
    def read(self, address): return self.mem.get(address, 0)
    def words(self, addresses): return tuple(self.mem.get(a, 0) for a in addresses)
    def block(self, a, n): return b''.join(struct.pack('<I', self.mem.get(a+i, 0)) for i in range(0, n, 4))
    def write_words(self, entries):
        self.writes += 1
        for a, w in entries: self.mem[a] = w
    def connection_snapshot(self): return (1, 4242)
    def pin_connection(self, epoch): pass
    def connection_is_pinned(self, epoch): return True
    def close(self): pass
    def load(self, profile=EX):
        for a, w in profile.signatures: self.mem[T.A+a] = w
        for i, (w,) in enumerate(struct.iter_unpack('<I', FAKE)): self.mem[N.START[profile.id]+4*i] = w
    def reset(self): self.mem.clear()


class AttachTests(unittest.TestCase):
    def setUp(self):
        digest = hashlib.sha256(FAKE).hexdigest()
        self.enterContext(mock.patch.dict(T.ORIGINAL, {EX.id: digest, JP.id: digest}))
        self.said = []; self.client = Client()
        self.slot = N.Slot('28011', 0, self.said.append, None)
        self.slot.listening = lambda: True
        self.enterContext(mock.patch.object(N, 'Pine', lambda *a, **k: self.client))

    def step(self, clock=lambda: 0.0):
        return self.slot.step(lambda profile: qualified_shim('nonblocking') if profile == 'tc4' else compiled(profile), clock=clock)

    def load_tc4(self):
        self.client.serial = 'nm00032'
        for a, w in zip(TF.ANCHORS, TF.ANCHOR_WORDS): self.client.mem[a] = w
        for i, (w,) in enumerate(struct.iter_unpack('<I', FAKE)): self.client.mem[ENTRY+4*i] = w
        self.enterContext(mock.patch.object(TC4, 'ORIGINAL_SHA256', hashlib.sha256(FAKE).hexdigest()))
        self.enterContext(mock.patch.object(TC4, '_generation', lambda pid: 'g'))
        self.enterContext(mock.patch.object(L, 'process_identity', lambda pid: 'g'))

    def messages(self): return [m for m in self.said if isinstance(m, str)]

    def test_boot_then_hook_without_pausing(self):
        self.client.serial = ''
        self.step(); self.assertIn('WAITING FOR GAME', self.messages()[-1])
        self.client.serial = 'nm00021'
        self.assertEqual(self.step(), N.FAST); self.assertIn('COBRA BOOTING', self.messages()[-1])
        self.client.load(); self.step()
        self.assertEqual(self.slot.state, 'hooked')
        self.assertIn('PINE.LINK CONNECTED (PLAYER 1, COBRA EX)', self.messages()[-1])
        image = self.slot.peer.image
        self.assertEqual(self.client.block(N.START[EX.id], len(image)), image)
        self.assertEqual(self.client.words((T.RING+0x10,)), (struct.unpack_from('<I', self.slot.peer.ring, 0x10)[0],))
        self.assertEqual(self.client.status, 0)

    def test_late_start_is_code_1_until_hard_reset(self):
        self.client.load(); self.client.mem[CTX] = 1
        self.step()
        self.assertEqual(self.slot.state, 'failed')
        self.assertEqual(self.messages()[-1], 'PORT 28011: PINE.LINK CONNECT FAILED. CLOSE AND RESTART GAME TO TRY AGAIN. (CODE 1)')
        self.assertEqual(self.client.writes, 0)
        self.step(); self.assertEqual(self.slot.state, 'failed')   # still the old boot
        self.client.reset(); self.step(); self.assertEqual(self.slot.state, 'booting')
        self.client.load(); self.step(); self.assertEqual(self.slot.state, 'hooked')

    def test_unexpected_code_is_code_2_after_grace(self):
        self.client.load(); self.client.mem[N.START[EX.id]] ^= 1
        self.assertEqual(self.step(lambda: 0.0), N.FAST); self.assertNotEqual(self.slot.state, 'failed')
        self.step(lambda: N.LOAD_GRACE+1)
        self.assertTrue(self.messages()[-1].endswith('(CODE 2)'))

    def test_ring_area_in_use_is_code_3(self):
        self.client.load(); self.client.mem[T.RING+0x2000] = 7
        self.step(); self.assertTrue(self.messages()[-1].endswith('(CODE 3)'))
        self.assertNotEqual(self.client.block(N.START[EX.id], 624)[:16], self.slot.peer.image[:16] if self.slot.peer else b'')

    def test_other_games_left_alone(self):
        self.client.serial = 'slus20001'; self.step()
        self.assertEqual(self.messages()[-1], 'PORT 28011: UNSUPPORTED GAME OR VERSION.')
        self.assertEqual(self.client.writes, 0)

    def test_mixed_revision_refused_before_writes(self):
        self.client.load(JP)
        self.slot.step(lambda profile: compiled(profile), expected=EX)
        self.assertIn('DIFFERENT COBRA REVISION', self.messages()[-1])
        self.assertEqual(self.client.writes, 0)

    def test_network_started_during_ring_install_never_replaces_rpc(self):
        self.client.load()
        write = self.client.write_words
        def advance(entries):
            write(entries)
            self.client.mem[CTX] = 1
        self.client.write_words = advance
        self.step()
        self.assertEqual(self.slot.state, 'failed')
        self.assertTrue(self.messages()[-1].endswith('(CODE 1)'))
        self.assertEqual(self.client.block(N.START[EX.id], 624), FAKE)

    def test_uncertain_write_refuses_retry(self):
        self.client.load()
        def broken(entries):
            raise OSError('simulated lost write response')
        self.client.write_words = broken
        self.step()
        self.assertEqual(self.slot.state, 'failed')
        self.assertTrue(self.messages()[-1].endswith('(CODE 2)'))
        self.step()
        self.assertEqual(self.slot.state, 'failed')

    def test_tc4_boot_then_hook(self):
        self.client.serial = 'nm00032'; self.step()
        self.assertIn('TIME CRISIS 4 BOOTING', self.messages()[-1])
        self.load_tc4(); self.step()
        self.assertEqual(self.slot.state, 'hooked'); self.assertIn('(PLAYER 1, TIME CRISIS 4)', self.messages()[-1])
        shim = qualified_shim('nonblocking')
        self.assertEqual(self.client.block(ENTRY, len(shim)), shim)
        self.assertEqual(self.client.read(L.RING+0x10), L.RING_MAGIC)

    def test_tc4_late_is_code_1(self):
        self.load_tc4(); self.client.mem[TF.COLD_WORDS[0]] = 5; self.step()
        self.assertTrue(self.messages()[-1].endswith('(CODE 1)')); self.assertEqual(self.client.writes, 0)

    def test_tc4_ring_collision_is_code_3(self):
        self.load_tc4(); self.client.mem[L.RING+0x2000] = 5; self.step()
        self.assertTrue(self.messages()[-1].endswith('(CODE 3)')); self.assertEqual(self.client.writes, 0)

    def test_tc4_network_started_during_ring_install(self):
        self.load_tc4(); write = self.client.write_words
        def advance(entries):
            write(entries); self.client.mem[TF.COLD_WORDS[0]] = 1
        self.client.write_words = advance; self.step()
        self.assertTrue(self.messages()[-1].endswith('(CODE 1)'))
        self.assertEqual(self.client.block(ENTRY, 624), FAKE)

    def test_tc4_uncertain_write_refuses_retry(self):
        self.load_tc4()
        def broken(entries): raise OSError('simulated lost write response')
        self.client.write_words = broken; self.step()
        self.assertTrue(self.messages()[-1].endswith('(CODE 2)'))
        self.step(); self.assertEqual(self.slot.state, 'failed')

    def test_mixed_games_refused_before_writes(self):
        self.load_tc4()
        self.slot.step(lambda profile: self.fail('must not build shim'), expected=EX)
        self.assertIn('DIFFERENT GAME', self.messages()[-1]); self.assertEqual(self.client.writes, 0)
        self.client.serial = EX.serial; self.client.load(EX)
        self.slot.step(lambda profile: self.fail('must not build shim'), expected='tc4')
        self.assertIn('DIFFERENT GAME', self.messages()[-1]); self.assertEqual(self.client.writes, 0)

    def test_jp_detected(self):
        self.client.load(JP); self.step()
        self.assertIn('COBRA JP', self.messages()[-1])


class TC4JoinTests(unittest.TestCase):
    def ring(self, role):
        peer = SimpleNamespace(p=Client(), shim=qualified_shim('nonblocking'))
        ring = L.Rings(peer, role); ring.install()
        return peer, ring

    def test_single_cabinet_close_then_late_ring_joins_current_epoch(self):
        _, a = self.ring(0); _, b = self.ring(1)
        s = L.Service(); rings = [a, None]; s.attach_rings(rings)
        cab = s.provider.cabinets[0]
        s.provider.resolve(cab, IPS[1]); handle = s.provider.create(cab, 0, PORT, 0).result
        s.provider.open(cab, handle)
        self.assertEqual(s.response(0, 'tx', 1, 3, pack(handle, -1).ljust(64, b'\0'), 64), pack(0))
        self.assertEqual(a.epoch, 1); self.assertEqual(b.epoch, 0)
        rings[1] = b; s.attach_rings(rings)
        self.assertEqual((a.epoch, b.epoch, b.p.read(L.RING+0x14)), (1, 1, 1))
        self.assertEqual(b.p.read(L.RING+12), 0)
        self.assertIsNone(s.ring_send(1, b'', epoch=0)); self.assertEqual(s.stale_ring_sends, [0, 1])

    def test_single_cabinet_empty_receive_times_out(self):
        now = [0.0]; s = L.Service(clock=lambda: now[0], idle_receive_seconds=1.0)
        _, a = self.ring(0); s.attach_rings([a, None])
        cab = s.provider.cabinets[0]; s.provider.resolve(cab, IPS[1])
        handle = s.provider.create(cab, 0, PORT, 0).result; s.provider.open(cab, handle)
        req = pack(handle, 0, SIZE, 500).ljust(64, b'\0')
        with mock.patch.object(L, 'RX_TIMEOUT_SECONDS', None):
            self.assertIsNone(s.response(0, 'rx', 1, 13, req, 1152))
            now[0] = 1.1
            self.assertEqual(struct.unpack_from('<i', s.response(0, 'rx', 1, 13, req, 1152))[0], -500)
        self.assertEqual(s.rx_timeouts, [1, 0])

    def test_run_serves_first_then_joins_second_in_either_order(self):
        for first in (0, 1):
            with self.subTest(first=first):
                peers = [self.ring(i)[0] for i in (0, 1)]; seen = []; added = False
                for peer in peers:
                    peer.tick = lambda i, service: seen.append(i)
                    peer.guard = lambda: None
                    peer.state = lambda allow_boot=False: None
                initial = [None, None]; initial[first] = peers[first]
                def join():
                    nonlocal added
                    if not seen: return []
                    if not added:
                        self.assertEqual(seen, [first]); added = True
                        return [(1-first, peers[1-first])]
                    if 1-first in seen: raise StopIteration('both served')
                    return []
                with self.assertRaisesRegex(StopIteration, 'both served'):
                    L.run(initial, 1, lambda *a, **k: None, join=join, rings_installed=True)
                self.assertTrue(added); self.assertIn(1-first, seen)

    def test_late_mixed_build_is_refused(self):
        a, _ = self.ring(0); b, _ = self.ring(1); b.shim = b'other'
        with self.assertRaisesRegex(RuntimeError, 'same build'):
            L.run([a, None], 1, join=lambda: [(1, b)], rings_installed=True)


if __name__ == '__main__':
    unittest.main()


class AttachedReaderDispatchTests(unittest.TestCase):
    def test_reader_started_on_first_cabinet_and_added_on_join(self):
        events = []
        peers = [SimpleNamespace(c=SimpleNamespace(client=SimpleNamespace(
            close=lambda i=i: events.append(('pine_close', i))))) for i in range(2)]
        reader = mock.Mock()
        reader.start.side_effect = lambda p: events.append(('start', list(p)))
        reader.add.side_effect = lambda p: events.append(('add', list(p)))
        reader.close.side_effect = lambda: events.append(('reader_close',))
        def serve(p, cabs, seconds, emit, readers, held, join):
            self.assertIs(readers, reader)
            self.assertEqual(events, [('start', peers[:1])])
            readers.step()
            self.assertEqual(join(), peers[1:]); readers.step()
            return 'finished'
        with mock.patch.object(T, '_serve', side_effect=serve):
            result = T.serve_attached(peers[:1], 1, lambda row: None,
                                      readers=reader, join=lambda: peers[1:])
        self.assertEqual(result, 'finished')
        self.assertEqual(events, [('start', peers[:1]), ('add', peers[1:]),
                                 ('reader_close',), ('pine_close', 0), ('pine_close', 1)])
        self.assertEqual(reader.step.call_count, 2)

    def test_partial_reader_start_failure_still_closes_models_and_pine(self):
        reader = mock.Mock(); peer = mock.Mock()
        reader.start.side_effect = RuntimeError('reader startup fault')
        with self.assertRaisesRegex(RuntimeError, 'reader startup fault'):
            T.serve_attached([peer], 1, lambda row: None, readers=reader)
        reader.close.assert_called_once(); peer.c.client.close.assert_called_once()


class ReaderDefaultTests(unittest.TestCase):
    """PCSX2x6 v0.3.0+ owns the Cobra card reader: START_NATIVE is link only by default."""

    def run_main(self, argv):
        import tempfile
        from pathlib import Path
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        with mock.patch.object(N.Path, 'home', return_value=Path(tmp.name)), \
                mock.patch.object(N, 'watch') as watch:
            N.main(argv)
        return watch.call_args.kwargs['readers']

    def test_link_only_by_default(self):
        self.assertIsNone(self.run_main(['--seconds', '1']))

    def test_no_readers_still_accepted(self):
        self.assertIsNone(self.run_main(['--seconds', '1', '--no-readers']))

    def test_legacy_readers_opt_in(self):
        self.assertTrue(callable(self.run_main(['--seconds', '1', '--readers'])))

    def test_reader_options_require_readers(self):
        with self.assertRaises(SystemExit):
            self.run_main(['--seconds', '1', '--reader-card', '1:blank'])
        with self.assertRaises(SystemExit):
            self.run_main(['--readers', '--no-readers'])
