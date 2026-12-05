"""Ridge Racer V (NM00001: RRV3 Ver. A, RRV1 Ver. A, RRV1 Ver. B, RRV2 Ver. B) System 246 i.LINK relay: offline checks."""
import copy
import json
import struct
import threading
import time
import unittest
from pathlib import Path

from engines.system246_ilsock_relay import (ENGINE, IDENTITY, MEMORY, PACKET, SIGNATURES, REVISIONS,
                                            BY_KEY, RRVLinkRelay, RRVSessionUncertain, load_profile, cli)
from protocol_registry import load, scan
from pine_sol import W

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / 'protocols' / 'rrv.nm00001.link.protocol'
M = MEMORY
N = PACKET['ring_entries']


class VM:
    """Word-addressed fake PINE endpoint that records every write batch."""

    def __init__(self, endpoint, side, guid=(0x07460008, 0x6415FFFF), rev=REVISIONS[0]):
        self.endpoint = endpoint
        self.identity = IDENTITY
        self.status = 0
        M = rev.memory
        self.M = M
        self.mem = {a: w for a, w in rev.signatures}
        self.mem.update({M['transport_state']: 3, M['active_side']: side, M['saved_side']: side,
                         M['local_guid']: guid[0], M['local_guid'] + 4: guid[1],
                         M['socket_ids']: 0, M['socket_ids'] + 4: 1, M['socket_ids'] + 8: 2})
        self.batches = []
        self.fail_writes = False
        self.closed = False

    def info(self):
        return self.identity, self.status

    def read(self, a):
        return self.mem.get(a, 0)

    def words(self, addrs):
        return tuple(self.mem.get(a, 0) for a in addrs)

    def write_words(self, entries):
        self.call(b''.join(W(a, v) for a, v in entries))

    def call(self, data):
        out = []
        writes = []
        i = 0
        while i < len(data):
            op = data[i]
            if op == 2:
                out.append(struct.pack('<I', self.mem.get(struct.unpack_from('<I', data, i + 1)[0], 0)))
                i += 5
            elif op == 6:
                writes.append(struct.unpack_from('<II', data, i + 1))
                i += 9
            else:
                raise AssertionError(op)
        if writes:
            if self.fail_writes:
                raise OSError('test transport failure')
            self.batches.append(writes)
            for a, v in writes:
                self.mem[a] = v
        return b''.join(out)

    def close(self):
        self.closed = True

    def stage(self, frame, command=0, fill=0x11):
        """Put a consistent datagram at the transmit address."""
        words = [fill + k for k in range(PACKET['message_bytes'] // 4)]
        words[0] = 0
        words[PACKET['frame_word']] = frame
        words[PACKET['payload_frame_word']] = frame
        words[PACKET['payload_command_halfword'] // 4] = command
        for k, w in enumerate(words):
            self.mem[self.M['transmit_message'] + 4 * k] = w
        return tuple(words)


class ProfileTests(unittest.TestCase):
    def test_bundled_profile_loads_and_is_registered(self):
        p = load(PROFILE)
        self.assertEqual((p.id, p.engine, p.identity), ('namco.rrv.nm00001', ENGINE, IDENTITY))
        self.assertEqual(p.signatures, REVISIONS)
        self.assertEqual(SIGNATURES, BY_KEY['rrv3a'].signatures)
        self.assertEqual(dict(p.memory), dict(MEMORY))
        reg = scan(ROOT / 'protocols')
        self.assertIn(IDENTITY, reg.entries)
        self.assertEqual(reg.issues, ())
        self.assertEqual(p.capabilities.attachment, 'explicit-pair')

    def test_beta_detection_and_pinned_pair(self):
        from hub.legacy_auto import RetailPairAdmission
        from hub.manager import HubManager
        from platforms.process import ProcessIdentity
        from tests.hub_synthetic_backend import SyntheticHubBackend

        class Backend(SyntheticHubBackend):
            observation_only = full_process_evidence = True

        class Cabinet(VM):
            def connection_process_snapshot(self):
                return 1, ProcessIdentity(int(self.endpoint), 7, 'windows-filetime'), False

            def pin_connection(self, epoch):
                self.pinned = epoch

            def unpin_connection(self, epoch):
                self.pinned = None

        cabinets = {str(28011 + side): Cabinet(str(28011 + side), side) for side in (0, 1)}
        registry = scan(ROOT / 'protocols')
        hub = HubManager(tuple(cabinets), client_factory=cabinets.__getitem__, probe=VM.info,
                         registry_provider=lambda: registry, backend=Backend(), beta=True)
        self.addCleanup(hub.close)
        second = cabinets['28012']
        address, word = SIGNATURES[0]
        second.mem[address] = 0
        hub.tick()
        pairs = RetailPairAdmission(hub, lambda: registry)
        self.assertIsNone(pairs.advance())
        second.mem[address] = word
        hub.tick()
        session = pairs.advance()
        self.assertIsNotNone(session)
        self.assertTrue(all(c.pinned == 1 for c in cabinets.values()))
        self.assertTrue(hub.stop_session(session))
        self.assertTrue(all(c.pinned is None for c in cabinets.values()))

    def mutated(self, field, value):
        d = json.loads(PROFILE.read_text())
        if isinstance(field, tuple):
            d[field[0]][field[1]] = value
        else:
            d[field] = value
        return d

    def test_any_unverified_value_is_rejected(self):
        cases = [(('memory', 'receive_ring'), '0x01F32200'),
                 (('revision', 'elf'), 'MAIN'),
                 (('revision', 'serial'), 'NM00012'),
                 (('packet', 'ring_entries'), 64),
                 (('node_assignment', 'ids_by_side'), [1, 0]),
                 (('node_assignment', 'type'), 'ee-instruction-patch-v1'),
                 ('engine', 'ee-ring-relay-v1'),
                 ('nodes', 3)]
        for field, value in cases:
            with self.subTest(field=field), self.assertRaises(ValueError):
                load_profile(PROFILE, self.mutated(field, value))
        for k in range(len(REVISIONS)):
            for field, value in (('elf_sha256', '0' * 64), ('data_shift', '0x00000100'),
                                 ('label', 'RRV2 Ver. C')):
                d = json.loads(PROFILE.read_text())
                d['revisions'][k][field] = value
                with self.subTest(revision=k, field=field), self.assertRaises(ValueError):
                    load_profile(PROFILE, d)
            d = json.loads(PROFILE.read_text())
            d['revisions'][k]['signatures'][3]['word'] = '0x00000000'
            with self.assertRaises(ValueError):
                load_profile(PROFILE, d)
        d = json.loads(PROFILE.read_text())
        d['revisions'].pop()
        with self.assertRaises(ValueError):
            load_profile(PROFILE, d)
        d = json.loads(PROFILE.read_text())
        d['extra'] = 1
        with self.assertRaises(ValueError):
            load_profile(PROFILE, d)

    def test_supervisor_never_auto_selects_arcade_identity(self):
        from pine_link import select_protocol
        reg = scan(ROOT / 'protocols')
        profile, status = select_protocol((IDENTITY, 0), (IDENTITY, 0), reg)
        self.assertIsNone(profile)
        self.assertIn('Arcade', status)


class PairTests(unittest.TestCase):
    def setUp(self):
        self.r = RRVLinkRelay(load(PROFILE))
        self.a, self.b = VM('/tmp/a.sock', 0), VM('/tmp/b.sock', 1)

    def test_order_by_pcb_id(self):
        self.assertEqual(self.r.order(self.b, self.a), (self.a, self.b))
        self.assertFalse(self.a.batches or self.b.batches)

    def test_same_pcb_id_refused_without_writes(self):
        self.b.mem[M['active_side']] = 0
        with self.assertRaisesRegex(RuntimeError, 'PCB ID'):
            self.r.order(self.a, self.b)
        self.assertFalse(self.a.batches or self.b.batches)

    def test_signature_identity_and_state_checks(self):
        self.b.mem[SIGNATURES[5][0]] ^= 1
        with self.assertRaisesRegex(RuntimeError, 'signatures match no'):
            self.r.order(self.a, self.b)
        self.b.mem[SIGNATURES[5][0]] ^= 1
        self.b.identity = ('nm00012', '00000000', '')
        with self.assertRaisesRegex(RuntimeError, 'identity'):
            self.r.order(self.a, self.b)
        self.b.identity = IDENTITY
        self.b.mem[M['transport_state']] = 2
        with self.assertRaisesRegex(RuntimeError, 'state'):
            self.r.order(self.a, self.b)
        self.b.mem[M['transport_state']] = 3
        self.b.status = 1
        with self.assertRaises(RuntimeError):
            self.r.order(self.a, self.b)
        self.assertFalse(self.a.batches or self.b.batches)

    def test_duplicate_endpoint_refused(self):
        with self.assertRaisesRegex(RuntimeError, 'Duplicate'):
            self.r.order(self.a, VM('/tmp/a.sock', 1))


class RevisionTests(unittest.TestCase):
    def test_signature_sets_are_disjoint(self):
        for r in REVISIONS:
            vm = VM('/tmp/a.sock', 0, rev=r)
            with self.subTest(revision=r.label):
                self.assertEqual([x.key for x in REVISIONS if RRVLinkRelay.holds(vm, x)], [r.key])

    def test_b_builds_use_shifted_map(self):
        for key in ('rrv1b', 'rrv2b'):
            r = BY_KEY[key]
            self.assertEqual(r.data_shift, 0x180)
            self.assertEqual(r.memory['transmit_message'], 0x01F32198)
            self.assertEqual(r.memory['node_rpc_buffer'], 0x00419B00)
            self.assertEqual(r.memory['active_side'], 0x01F0CB7C)
            self.assertEqual(r.memory['producer_index'], 0x01F7A4A4)
        self.assertIs(BY_KEY['rrv1a'].memory, MEMORY)

    def test_each_revision_orders_binds_and_delivers(self):
        for r in REVISIONS:
            with self.subTest(revision=r.label):
                relay = RRVLinkRelay(load(PROFILE))
                a, b = VM('/tmp/a.sock', 0, rev=r), VM('/tmp/b.sock', 1, rev=r)
                self.assertEqual(relay.order(b, a), (a, b))
                self.assertIs(relay.rev, r)
                relay.guard(a)
                relay.bind((a, b))
                self.assertEqual(b.words((r.memory['node_rpc_buffer'], r.memory['node_cache'])), (1, 1))
                self.assertTrue(relay.deliver(a, b, 1, a.stage(4)))
                self.assertEqual(b.batches[-1][-1], (r.memory['producer_index'], 1))
                relay.unbind()
                self.assertEqual(b.words((r.memory['node_rpc_buffer'], r.memory['node_cache'])), (0, 0))
                written = {addr for batch in b.batches for addr, _ in batch}
                other = MEMORY if r.data_shift else BY_KEY['rrv1b'].memory
                self.assertFalse(written & set(other.values()))

    def test_mixed_revisions_refused_without_writes(self):
        for x, y in (('rrv3a', 'rrv1a'), ('rrv1b', 'rrv2b'), ('rrv3a', 'rrv2b')):
            a, b = VM('/tmp/a.sock', 0, rev=BY_KEY[x]), VM('/tmp/b.sock', 1, rev=BY_KEY[y])
            with self.subTest(pair=(x, y)), self.assertRaisesRegex(RuntimeError, 'revisions differ'):
                RRVLinkRelay(load(PROFILE)).order(a, b)
            self.assertFalse(a.batches or b.batches)

    def test_guard_follows_identified_revision(self):
        r = RRVLinkRelay(load(PROFILE))
        a, b = VM('/tmp/a.sock', 0, rev=BY_KEY['rrv2b']), VM('/tmp/b.sock', 1, rev=BY_KEY['rrv2b'])
        r.order(a, b)
        r.guard(a)
        a.mem[BY_KEY['rrv2b'].signatures[-1][0]] = BY_KEY['rrv1b'].signatures[-1][1]
        with self.assertRaisesRegex(RuntimeError, 'RRV2 Ver. B'):
            r.guard(a)


class NodeBindingTests(unittest.TestCase):
    def setUp(self):
        self.r = RRVLinkRelay(load(PROFILE))
        self.a, self.b = VM('/tmp/a.sock', 0), VM('/tmp/b.sock', 1)
        self.nodes = (M['node_rpc_buffer'], M['node_cache'])

    def test_bind_only_pcb2_and_restore(self):
        self.r.bind((self.a, self.b))
        self.assertFalse(self.a.batches)
        self.assertEqual(self.b.words(self.nodes), (1, 1))
        self.r.unbind()
        self.assertEqual(self.b.words(self.nodes), (0, 0))
        self.assertEqual(len(self.b.batches), 2)

    def test_unexpected_node_words_not_touched(self):
        self.b.mem[M['node_cache']] = 5
        with self.assertRaises(RuntimeError):
            self.r.bind((self.a, self.b))
        self.assertFalse(self.b.batches)
        self.r.unbind()
        self.a.mem[M['node_rpc_buffer']] = 1
        with self.assertRaises(RuntimeError):
            RRVLinkRelay(load(PROFILE)).bind((self.a, VM('/tmp/c.sock', 1)))
        self.assertFalse(self.a.batches)

    def test_rebind_after_guest_reinit(self):
        self.r.bind((self.a, self.b))
        self.b.mem[M['node_cache']] = 0          # Init_ilink memset
        self.r.rebind_if_cleared()
        self.assertEqual(self.b.words(self.nodes), (1, 1))
        self.assertEqual(self.r.rebinds, 1)
        self.r.rebind_if_cleared()
        self.assertEqual(self.r.rebinds, 1)
        self.b.mem[M['node_cache']] = 9
        with self.assertRaises(RuntimeError):
            self.r.rebind_if_cleared()

    def test_ready_needs_init_and_live_link_service(self):
        from unittest.mock import patch
        tick = iter(range(1, 100))
        def advance(_):
            for p in (self.a, self.b):
                p.stage(next(tick))
        with patch('engines.system246_ilsock_relay.time.sleep', side_effect=advance):
            self.assertTrue(self.r.ready((self.a, self.b)))
        with patch('engines.system246_ilsock_relay.time.sleep', side_effect=lambda _: None):
            self.assertFalse(self.r.ready((self.a, self.b)))   # frame not moving
        self.b.mem[M['socket_ids'] + 8] = 0                    # before Init_ilink
        with patch('engines.system246_ilsock_relay.time.sleep', side_effect=advance):
            self.assertFalse(self.r.ready((self.a, self.b)))
        self.assertFalse(self.a.batches or self.b.batches)

    def test_guest_changed_value_left_alone_and_reported(self):
        self.r.bind((self.a, self.b))
        self.b.mem[M['node_cache']] = 7
        with self.assertRaises(RRVSessionUncertain):
            self.r.unbind()
        self.assertEqual(self.b.mem[M['node_cache']], 7)
        self.assertEqual(len(self.b.batches), 1)

    def test_already_restored_is_quiet(self):
        self.r.bind((self.a, self.b))
        self.b.mem[M['node_cache']] = self.b.mem[M['node_rpc_buffer']] = 0
        self.r.unbind()
        self.assertEqual(len(self.b.batches), 1)


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.r = RRVLinkRelay(load(PROFILE))
        self.a, self.b = VM('/tmp/a.sock', 0), VM('/tmp/b.sock', 1, guid=(0x07460008, 0x1564FFFF))

    def test_one_batch_ring_then_bookkeeping_then_producer(self):
        words = self.a.stage(100)
        self.b.mem[M['producer_index']] = 7
        self.b.mem[M['consumer_index']] = 7
        self.b.mem[M['rx_count']] = 41
        self.assertTrue(self.r.deliver(self.a, self.b, 1, words))
        self.assertEqual(len(self.b.batches), 1)
        batch = self.b.batches[0]
        base = M['receive_ring'] + 7 * PACKET['ring_stride']
        self.assertEqual(batch[:len(words)], [(base + 4 * i, w) for i, w in enumerate(words)])
        self.assertEqual(batch[-1], (M['producer_index'], 8))
        tail = dict(batch[len(words):-1])
        self.assertEqual(tail[M['rx_count']], 42)
        self.assertEqual(tail[M['last_peer_word1']], words[1])
        self.assertEqual(tail[M['last_peer_word4']], words[4])
        self.assertEqual(tail[M['last_peer_word15']], words[15])
        self.assertNotIn(M['transport_state'], tail)
        self.assertLessEqual(len(batch), 100)
        self.assertFalse(self.a.batches)

    def test_wrap_and_full_ring(self):
        self.b.mem[M['producer_index']] = N - 1
        self.b.mem[M['consumer_index']] = 3
        self.assertTrue(self.r.deliver(self.a, self.b, 1, self.a.stage(1)))
        self.assertEqual(self.b.mem[M['producer_index']], 0)
        self.b.mem[M['consumer_index']] = 1
        self.assertFalse(self.r.deliver(self.a, self.b, 1, self.a.stage(2)))
        self.assertEqual(len(self.b.batches), 1)
        self.assertEqual(self.r.stats[1]['ring_full'], 1)

    def test_single_state_does_discovery(self):
        self.b.mem[M['transport_state']] = 0
        self.r.deliver(self.a, self.b, 1, self.a.stage(5))
        batch = self.b.batches[0]
        self.assertEqual(batch[:2], [(M['peer_address'], 0x07460008), (M['peer_address'] + 4, 0x6415FFFF)])
        self.assertEqual(batch[-2:], [(M['transport_state'], 1), (M['producer_index'], 1)])
        self.assertEqual(self.r.stats[1]['discovered'], 1)

    def test_gsreset_sets_sync(self):
        self.b.mem[M['transport_state']] = 1
        self.r.deliver(self.a, self.b, 1, self.a.stage(5, command=6))
        self.assertEqual(self.b.batches[0][-2], (M['transport_state'], 3))
        self.assertEqual(self.r.stats[1]['gsreset'], 1)

    def test_bad_receiver_state_refuses(self):
        self.b.mem[M['producer_index']] = N
        with self.assertRaises(RuntimeError):
            self.r.deliver(self.a, self.b, 1, self.a.stage(5))
        self.assertFalse(self.b.batches)

    def test_capture_rejects_torn_and_repeats(self):
        self.a.stage(9)
        self.assertIsNotNone(self.r.capture(0, self.a))
        self.assertIsNone(self.r.capture(0, self.a))
        self.a.stage(10)
        self.a.mem[M['transmit_message'] + 4 * PACKET['payload_frame_word']] = 3
        self.assertIsNone(self.r.capture(0, self.a))            # never consistent
        self.assertEqual(self.r.stats[0]['torn'], 3)
        orig = self.a.words
        flips = iter([0, 1])

        def unstable(addrs):
            w = list(orig(addrs))
            w[20] ^= next(flips, 0)
            return tuple(w)
        self.a.words = unstable
        self.a.stage(11)
        self.assertIsNotNone(self.r.capture(0, self.a))         # settles on a re-read
        self.assertEqual(self.r.stats[0]['torn'], 5)

    def test_unchanged_frame_costs_one_read(self):
        self.a.stage(9)
        self.r.capture(0, self.a)
        calls = []
        self.a.words = lambda addrs: calls.append(addrs) or ()
        self.assertIsNone(self.r.capture(0, self.a))
        self.assertEqual(calls, [])

    def test_frame_gaps_are_counted(self):
        for f in (1, 2, 4, 9, 10):
            self.a.stage(f)
            self.assertIsNotNone(self.r.capture(0, self.a))
        s = self.r.stats[0]
        self.assertEqual((s['missed'], s['max_gap'], s['input_gaps']), (5, 4, 1))

    def test_long_jump_is_a_stall_and_backwards_a_reset(self):
        for f in (10, 2000, 3):
            self.a.stage(f)
            self.r.capture(0, self.a)
        s = self.r.stats[0]
        self.assertEqual((s['stalls'], s['max_stall'], s['resets']), (1, 1989, 1))
        self.assertEqual((s['missed'], s['input_gaps']), (0, 0))

    def test_no_fps_across_a_frame_counter_reset(self):
        from unittest.mock import patch
        clock = iter([100.0, 110.0, 120.0])
        with patch('engines.system246_ilsock_relay.time.monotonic', side_effect=lambda: next(clock)):
            self.a.stage(100); self.r.capture(0, self.a)
            self.r.summary((self.a, self.b))
            self.a.stage(0); self.r.capture(0, self.a)            # reset
            self.a.stage(110); self.r.capture(0, self.a)
            self.assertIsNone(self.r.summary((self.a, self.b))[0]['fps'])
            self.a.stage(710); self.r.capture(0, self.a)
            self.assertEqual(self.r.summary((self.a, self.b))[0]['fps'], 60.0)

    def test_summary_shows_delivery_gaps_and_rate_per_console(self):
        from unittest.mock import patch
        clock = iter([100.0, 110.0])
        with patch('engines.system246_ilsock_relay.time.monotonic', side_effect=lambda: next(clock)):
            self.a.stage(1); self.r.capture(0, self.a)
            first = self.r.summary((self.a, self.b))
            self.a.stage(601); self.r.capture(0, self.a)          # 600 frames in 10 s
            self.b.mem[M['consumer_index']] = 1                    # ring full for b
            self.r.deliver(self.a, self.b, 1, self.a.stage(602))
            second = self.r.summary((self.a, self.b))
        self.assertIsNone(first[0]['fps'])
        self.assertEqual(second[0]['fps'], 60.0)
        self.assertIsNone(second[1]['fps'])
        self.assertEqual((second[1]['rx'], second[1]['ring_full']), (0, 1))
        self.assertEqual(second[1]['stalls'], 0)                   # 599-frame gap is a gap
        self.assertEqual((second[1]['max_gap'], second[1]['input_gaps']), (599, 1))


class RunTests(unittest.TestCase):
    def setUp(self):
        self.r = RRVLinkRelay(load(PROFILE))
        self.r.ready = lambda pcbs: True
        self.a, self.b = VM('/tmp/a.sock', 0), VM('/tmp/b.sock', 1)
        self.lines = []

    def emit(self, *a, **k):
        self.lines.append(' '.join(str(x) for x in a))

    def test_session_relays_both_ways_and_restores(self):
        stop = threading.Event()
        frames = iter(range(1, 50))
        orig = self.a.read

        def ticking(addr):
            if addr == M['transmit_message'] + 4 * PACKET['frame_word']:
                f = next(frames, None)
                if f is None:
                    stop.set()
                elif f % 2:
                    self.a.stage(f); self.b.stage(f)
            return orig(addr)
        self.a.read = ticking
        self.r.run(self.b, self.a, stop, time.monotonic() + 5, emit=self.emit)
        self.assertGreater(self.r.stats[0]['delivered'], 3)
        self.assertGreater(self.r.stats[1]['delivered'], 3)
        self.assertEqual(self.b.words((M['node_rpc_buffer'], M['node_cache'])), (0, 0))
        self.assertTrue(any('ACTIVE' in l for l in self.lines))

    def test_failure_mid_session_still_restores(self):
        stop = threading.Event()
        self.a.stage(1)
        self.b.stage(1)
        self.b.mem[M['producer_index']] = N + 5
        with self.assertRaises(RuntimeError):
            self.r.run(self.a, self.b, stop, time.monotonic() + 5, emit=self.emit)
        self.assertEqual(self.b.words((M['node_rpc_buffer'], M['node_cache'])), (0, 0))

    def test_cli_requires_registered_profile(self):
        self.assertEqual(cli(['/x', '/y', '--protocol-dir', str(ROOT / 'tests')], lambda e: VM(e, 0)), 2)


if __name__ == '__main__':
    unittest.main()
