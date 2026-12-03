"""Synthetic Windows Cobra timing policy: strict boundaries, timed full checks while relaying."""
import os
import unittest
from unittest.mock import Mock, patch

from adapters.cobra.windows_session import WindowsDirectPeer
from arcade_profiles import EX, ee_address as A
from pine_sol import W
from platforms.windows import WindowsBackend
from research.cobra_live_profile import LiveMap
from tests.test_cobra_windows_direct import Client

SECOND = 1_000_000_000
ENV_KEYS = ('PINE_COBRA_WINDOWS_FULL_CHECKS', 'PINE_COBRA_WINDOWS_FULL_CHECK_MS')


class TimedCheckTests(unittest.TestCase):
    def peer(self, env=None):
        backend = WindowsBackend()
        client = Client('28011', backend)
        client.connection_process_snapshot = Mock(wraps=client.connection_process_snapshot)
        client.call = Mock(return_value=b'')
        watch = Mock()
        watch.current.return_value = client.identity
        watch.alive.return_value = True
        backend.watch_process = Mock(return_value=watch)
        self.clock = 1_000 * SECOND
        clock = patch('adapters.cobra.windows_session.time.monotonic_ns', side_effect=lambda: self.clock)
        clock.start(); self.addCleanup(clock.stop)
        clean = {k: v for k, v in os.environ.items() if k not in ENV_KEYS}
        clean.update(env or {})
        with patch.dict(os.environ, clean, clear=True):
            peer = WindowsDirectPeer(client, backend)
        self.addCleanup(peer.close_watch)
        peer.pin()
        return peer, client, watch

    def enable(self, peer, role=0):
        m = LiveMap(EX)
        peer.arm(role, peer.check)
        peer.call(W(A(m.mirror), role)+W(A(m.flags), 0x61 + 8 * role))
        peer.enable_relay()
        return W(A(m.rx+4), 1)+W(A(m.rx), 2)

    def test_default_interval_is_one_second(self):
        peer, _, _ = self.peer()
        self.assertEqual(peer.full_check_interval_ns, SECOND)
        self.assertEqual(peer.timing()['read_verification_policy'], 'timed-1000ms')

    def test_env_bounds_and_full_control(self):
        peer, _, _ = self.peer({'PINE_COBRA_WINDOWS_FULL_CHECK_MS': '5'})
        self.assertEqual(peer.full_check_interval_ns, 50_000_000)
        peer, _, _ = self.peer({'PINE_COBRA_WINDOWS_FULL_CHECK_MS': '99999'})
        self.assertEqual(peer.full_check_interval_ns, SECOND)
        peer, c, _ = self.peer({'PINE_COBRA_WINDOWS_FULL_CHECKS': '1'})
        self.enable(peer)
        c.connection_process_snapshot.reset_mock()
        peer.read(0)
        self.assertEqual(c.connection_process_snapshot.call_count, 2)
        self.assertEqual(peer.timing()['read_verification_policy'], 'full')

    def test_pre_relay_boundaries_are_always_full(self):
        peer, c, _ = self.peer()
        c.connection_process_snapshot.reset_mock()
        peer.read(0)
        peer.read(0)
        self.assertEqual(c.connection_process_snapshot.call_count, 4)

    def test_relay_reads_and_writes_are_cheap_until_interval(self):
        peer, c, watch = self.peer(); packet = self.enable(peer)
        c.connection_process_snapshot.reset_mock()
        peer.read(0); peer.block(0, 4); peer.call(packet)
        self.assertEqual(c.connection_process_snapshot.call_count, 0)
        self.assertGreaterEqual(peer.fast_checks, 7)
        self.assertTrue(watch.alive.called)
        self.clock += SECOND
        peer.read(0)
        self.assertEqual(c.connection_process_snapshot.call_count, 1)
        peer.read(0)
        self.assertEqual(c.connection_process_snapshot.call_count, 1)

    def test_metadata_reads_stay_strict(self):
        peer, c, _ = self.peer(); self.enable(peer)
        c.connection_process_snapshot.reset_mock()
        peer.info()
        self.assertEqual(c.connection_process_snapshot.call_count, 2)

    def test_second_cabinet_timer_is_staggered(self):
        peer, c, _ = self.peer(); self.enable(peer, role=1)
        c.connection_process_snapshot.reset_mock()
        self.clock += SECOND // 2
        peer.read(0)
        self.assertEqual(c.connection_process_snapshot.call_count, 1)

    def test_dead_handle_or_changed_pin_rejects_before_read_and_write(self):
        for lost in ('watch', 'pin'):
            for op in ('read', 'write'):
                with self.subTest(lost=lost, op=op):
                    peer, c, watch = self.peer(); packet = self.enable(peer)
                    c.read = Mock(return_value=0)
                    c.call.reset_mock()
                    if lost == 'watch':
                        watch.alive.return_value = False
                        watch.current.return_value = None
                    else:
                        c.epoch += 1
                    with self.assertRaisesRegex(RuntimeError, 'generation changed'):
                        peer.read(0) if op == 'read' else peer.call(packet)
                    c.read.assert_not_called()
                    c.call.assert_not_called()
                    self.assertIsNone(peer._last_full_check_ns)

    def test_failed_post_read_check_discards_result(self):
        peer, c, watch = self.peer(); self.enable(peer)
        def read(address):
            watch.alive.return_value = False
            return 42
        c.read = read
        with self.assertRaisesRegex(RuntimeError, 'generation changed'):
            peer.read(0)
        self.assertIsNone(peer._last_full_check_ns)

    def test_ownership_change_caught_by_timed_full_check(self):
        peer, c, _ = self.peer(); packet = self.enable(peer)
        c.owned = True
        self.clock += SECOND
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
        c.connection_process_snapshot.reset_mock()
        c.read = Mock(return_value=0)
        peer.read(0)
        self.assertGreaterEqual(c.connection_process_snapshot.call_count, 1)

    def test_cancellation_stops_cached_read(self):
        peer, c, _ = self.peer(); self.enable(peer)
        peer.cancel = Mock(side_effect=RuntimeError('cancelled'))
        c.read = Mock(return_value=0)
        with self.assertRaisesRegex(RuntimeError, 'cancelled'):
            peer.read(0)
        c.read.assert_not_called()
        self.assertIsNone(peer._last_full_check_ns)


class PineSnapshotLockTests(unittest.TestCase):
    def test_process_evidence_runs_outside_pine_lock(self):
        from pine_sol import Pine
        backend = Mock()
        backend.full_process_evidence = True
        client = Pine('28011', backend=backend)
        client._socket = object(); client._epoch = 3
        seen = []
        def evidence(sock):
            seen.append(client._lock.locked())
            return 'ident', False
        backend.peer_process_evidence.side_effect = evidence
        self.assertEqual(client.connection_process_snapshot(), (3, 'ident', False))
        self.assertEqual(seen, [False])

    def test_socket_change_during_query_fails_closed(self):
        from pine_sol import Pine
        backend = Mock()
        backend.full_process_evidence = True
        client = Pine('28011', backend=backend)
        client._socket = object(); client._epoch = 3
        def evidence(sock):
            client._socket = object(); client._epoch = 4
            return 'ident', False
        backend.peer_process_evidence.side_effect = evidence
        self.assertIsNone(client.connection_process_snapshot())


if __name__ == '__main__':
    unittest.main()
