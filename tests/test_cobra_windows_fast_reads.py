"""Synthetic Task 6B experiment: full writes and bounded read checks."""
import os
import unittest
from unittest.mock import Mock, patch

from adapters.cobra.windows_session import WindowsDirectPeer
from arcade_profiles import EX, ee_address as A
from pine_sol import W
from platforms.windows import WindowsBackend
from research.cobra_live_profile import LiveMap
from tests.test_cobra_windows_direct import Client


class FastReadTests(unittest.TestCase):
    def peer(self, enabled=True):
        backend = WindowsBackend()
        client = Client('28011', backend)
        client.connection_process_snapshot = Mock(wraps=client.connection_process_snapshot)
        client.call = Mock(return_value=b'')
        watch = Mock()
        watch.current.return_value = client.identity
        backend.watch_process = Mock(return_value=watch)
        self.clock = 1_000_000_000
        clock = patch('adapters.cobra.windows_session.time.monotonic_ns', side_effect=lambda: self.clock)
        clock.start(); self.addCleanup(clock.stop)
        with patch.dict(os.environ, {'PINE_COBRA_WINDOWS_FAST_READS': '1' if enabled else '0'}):
            peer = WindowsDirectPeer(client, backend)
        self.addCleanup(peer.close_watch)
        peer.pin()
        return peer, client, watch

    def enable(self, peer):
        m = LiveMap(EX)
        peer.arm(0, peer.check)
        peer.call(W(A(m.mirror), 0)+W(A(m.flags), 0x61))
        peer.enable_relay()
        return W(A(m.rx+4), 1)+W(A(m.rx), 2)

    def test_default_and_pre_arm_are_full(self):
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                peer, c, _ = self.peer(enabled)
                c.connection_process_snapshot.reset_mock()
                peer.read(0)
                self.assertEqual(c.connection_process_snapshot.call_count, 2)
                if not enabled:
                    self.enable(peer)
                    c.connection_process_snapshot.reset_mock()
                    peer.read(0)
                    self.assertEqual(c.connection_process_snapshot.call_count, 2)

    def test_read_refresh_at_deadline_and_metadata_full(self):
        peer, c, _ = self.peer(); self.enable(peer)
        c.connection_process_snapshot.reset_mock()
        peer.read(0); peer.block(0, 4)
        self.assertEqual(c.connection_process_snapshot.call_count, 0)
        self.assertEqual(peer.fast_checks, 4)
        self.clock += peer.READ_VERIFY_INTERVAL_NS
        peer.read(0)
        self.assertEqual(c.connection_process_snapshot.call_count, 1)
        peer.info()
        self.assertEqual(c.connection_process_snapshot.call_count, 3)

    def test_dead_handle_or_changed_pin_rejects_before_read(self):
        for lost in ('watch', 'pin'):
            with self.subTest(lost=lost):
                peer, c, watch = self.peer(); self.enable(peer)
                c.read = Mock(return_value=0)
                if lost == 'watch': watch.current.return_value = None
                else: c.epoch += 1
                with self.assertRaisesRegex(RuntimeError, 'generation changed'):
                    peer.read(0)
                c.read.assert_not_called()
                self.assertIsNone(peer._last_full_check_ns)

    def test_failed_post_read_check_discards_result(self):
        peer, c, watch = self.peer(); self.enable(peer)
        def read(address):
            watch.current.return_value = None
            return 42
        c.read = read
        with self.assertRaisesRegex(RuntimeError, 'generation changed'):
            peer.read(0)
        self.assertIsNone(peer._last_full_check_ns)

    def test_full_write_checks_not_cached(self):
        peer, c, _ = self.peer(); packet = self.enable(peer)
        c.connection_process_snapshot.reset_mock()
        peer.call(packet)
        # Pair health, own pre-write, own post-write. All full checks.
        self.assertEqual(c.connection_process_snapshot.call_count, 3)
        c.owned = True
        c.call.reset_mock()
        with self.assertRaisesRegex(RuntimeError, 'generation changed'):
            peer.call(packet)
        c.call.assert_not_called()

    def test_read_error_does_not_replay_and_invalidates_evidence(self):
        peer, c, _ = self.peer(); self.enable(peer)
        c.read = Mock(side_effect=EOFError('lost reply'))
        with self.assertRaises(EOFError): peer.read(0)
        c.read.assert_called_once_with(0)
        self.assertIsNone(peer._last_full_check_ns)

    def test_expiry_during_liveness_check_forces_full_refresh(self):
        peer, c, watch = self.peer(); self.enable(peer)
        def current():
            self.clock += 3_000_000
            return peer.identity
        watch.current.side_effect = current
        self.clock += 4_000_000
        c.connection_process_snapshot.reset_mock()
        peer._check_read()
        self.assertEqual(c.connection_process_snapshot.call_count, 1)

    def test_cancellation_stops_cached_read(self):
        peer, c, _ = self.peer(); self.enable(peer)
        peer.cancel = Mock(side_effect=RuntimeError('cancelled'))
        c.read = Mock(return_value=0)
        with self.assertRaisesRegex(RuntimeError, 'cancelled'):
            peer.read(0)
        c.read.assert_not_called()
        self.assertIsNone(peer._last_full_check_ns)
