"""Host-side scheduling regressions; no emulator, media or native toolchain."""
import unittest
from unittest.mock import Mock, patch

from research.cobra_host_contract import Dispatcher, Service, Request, pack
from research.cobra_runtime_trial import Peer, Port, TimingWindow, POLL


class FakePort:
    def __init__(self):
        self.row = Request(0, 0, 0, 0, 64, 0, 0)
        self.data = bytes(2112)
        self.events = []
        self.fail_guard = None
        self.guards = 0

    def poll_guard(self):
        self.events.append('poll')

    def guard(self):
        self.guards += 1
        self.events.append('guard')
        if self.guards == self.fail_guard:
            raise RuntimeError('lost full guard')

    def record(self):
        return self.row

    def read(self, n):
        return self.data[:n]

    def write(self, reply):
        self.events.append('write')
        self.data = reply + self.data[len(reply):]

    def complete(self, seq):
        self.events.append('ack')
        self.row = Request(seq, seq, self.row.op, self.row.send,
                           self.row.reply, 0, 0)


class SchedulingTests(unittest.TestCase):
    def test_idle_reads_do_not_repeat_full_guard(self):
        d = Dispatcher(Service())
        p = FakePort()
        for _ in range(20):
            self.assertFalse(d.tick(0, 'tx', p))
        self.assertEqual(p.events, ['poll'] * 20)

    def test_new_request_keeps_both_publication_guards(self):
        d = Dispatcher(Service())
        p = FakePort()
        p.row = Request(1, 0, 0x1e, 0, 64, 0, 0)
        self.assertTrue(d.tick(0, 'tx', p))
        self.assertEqual(p.events, ['poll', 'guard', 'guard', 'write', 'guard', 'ack'])
        self.assertEqual(d.last[(0, 'tx')], 1)

    def test_lost_guard_never_acknowledges(self):
        for fail in (1, 2, 3):
            with self.subTest(fail=fail):
                d = Dispatcher(Service())
                p = FakePort()
                p.row = Request(1, 0, 0x1e, 0, 64, 0, 0)
                p.fail_guard = fail
                with self.assertRaisesRegex(RuntimeError, 'lost full guard'):
                    d.tick(0, 'tx', p)
                self.assertTrue(d.retired)
                self.assertNotIn('ack', p.events)
                self.assertEqual('write' in p.events, fail == 3)

    def test_pending_receive_is_read_only_until_reply(self):
        now = [0.]
        clock = lambda: now[0]
        service = Service(clock)
        service.phase[0] = 'open'
        d = Dispatcher(service, clock)
        p = FakePort()
        p.row = Request(1, 0, 13, 64, 128, 0, 0)
        p.data = pack(1, 0, 64, 1000).ljust(2112, b'\0')
        self.assertFalse(d.tick(0, 'rx', p))
        for _ in range(5):
            self.assertFalse(d.tick(0, 'rx', p))
        self.assertEqual(p.guards, 1)
        now[0] = 1.
        self.assertTrue(d.tick(0, 'rx', p))
        self.assertEqual(p.guards, 3)
        self.assertEqual(p.events[-4:], ['guard', 'write', 'guard', 'ack'])

    def test_receive_wait_and_publication_are_separate(self):
        now = [0.]
        clock = lambda: now[0]
        service = Service(clock)
        service.phase[0] = 'open'
        d = Dispatcher(service, clock)
        p = FakePort()
        p.row = Request(1, 0, 13, 64, 128, 0, 0)
        p.data = pack(1, 0, 64, 1000).ljust(2112, b'\0')
        self.assertFalse(d.tick(0, 'rx', p))
        now[0] = .25
        self.assertFalse(d.tick(0, 'rx', p))
        self.assertEqual(service.receive_timeouts, [0, 0])
        now[0] = 1.
        original_write = p.write
        def delayed_write(reply):
            original_write(reply)
            now[0] += .003
        p.write = delayed_write
        self.assertTrue(d.tick(0, 'rx', p))
        ready, publish = d.completed_timing[(0, 'rx')]
        self.assertAlmostEqual(ready, 1.)
        self.assertAlmostEqual(publish, .003)
        self.assertEqual(service.receive_timeouts, [1, 0])
        self.assertFalse(d.first_seen)

    def test_receive_data_is_not_a_timeout(self):
        now = [0.]
        clock = lambda: now[0]
        service = Service(clock)
        service.phase[0] = 'open'
        d = Dispatcher(service, clock)
        p = FakePort()
        p.row = Request(1, 0, 13, 64, 128, 0, 0)
        p.data = pack(1, 0, 64, 1000).ljust(2112, b'\0')
        self.assertFalse(d.tick(0, 'rx', p))
        now[0] = .03
        service.queue[0].append(b'packet')
        self.assertTrue(d.tick(0, 'rx', p))
        self.assertEqual(service.receive_timeouts, [0, 0])
        self.assertEqual(service.received, [1, 0])
        self.assertEqual(d.completed_timing[(0, 'rx')], (.03, 0.))

    def test_cheap_poll_checks_pin_and_refreshes_full_guard(self):
        p = Peer.__new__(Peer)
        p.c = Mock()
        p.p = Mock()
        p.p.connection_is_pinned.return_value = True
        p.epoch = 1
        p.last_full_guard = 10.
        p.guard = Mock()
        with patch('research.cobra_runtime_trial.time.monotonic', return_value=10.01):
            p.poll_guard()
            p.guard.assert_not_called()
            p.c.check_owner.assert_called_once()
            p.p.connection_is_pinned.return_value = False
            with self.assertRaisesRegex(RuntimeError, 'lost pinned'):
                p.poll_guard()
        with patch('research.cobra_runtime_trial.time.monotonic', return_value=10.2):
            p.poll_guard()
            p.guard.assert_called_once()

    def test_guard_reports_paused_cabinet(self):
        p = Peer.__new__(Peer)
        p.installed = True
        p.role = 1
        p.status = Mock(return_value=1)
        with self.assertRaisesRegex(RuntimeError, 'PCB2: VM not running .*status=1'):
            p.guard()

    def test_batched_record_retains_context_and_role_checks(self):
        peer = Mock()
        peer.start = 0x1000
        peer.layout = POLL
        peer.contexts = {'rx': 0x2000}
        peer.profile.selector = 0x3000
        peer.role = 1
        p = Port(peer, 'rx')
        peer.p.words.return_value = (1, 0, 13, 64, 128, 0, 0, 0x80001201, 0x840, 1)
        self.assertEqual(p.record().op, 13)
        peer.p.words.assert_called_once()
        peer.p.words.return_value = (1, 0, 13, 64, 128, 0, 0, 0x80001201, 0x840, 0)
        with self.assertRaisesRegex(RuntimeError, 'PCB role'):
            p.record()

    def test_timing_is_bounded_and_resets_each_sample(self):
        timings = TimingWindow()
        timings.add('reader_step', .002)
        timings.add('reader_step', .004)
        self.assertEqual(timings.take(), {'reader_step': {'count': 2, 'mean_ms': 3., 'max_ms': 4.}})
        self.assertEqual(timings.take(), {})

    def test_ex_sample_observes_original_game_phase_without_writes(self):
        from arcade_profiles import EX
        p = Peer.__new__(Peer)
        p.profile = EX
        p.guard = Mock()
        p.p = Mock()
        p.p.words.return_value = (0, 8020, 8020, 1, 0xffffffff, 0xffffffff,
                                  3, 3, 512, 32, 0x1234, 0, 0x020304,
                                  89, 1, 0xffffffff, 86, 2, 0)
        state = p.state()
        self.assertEqual(state['game_link_counter'], 0x1234)
        self.assertEqual(state['native_sequence'],
                         {'mismatches': 4, 'expected': 3, 'ack': 2})
        self.assertEqual(state['coop_records']['local'],
                         {'phase': 89, 'selection': 1, 'status': -1})
        self.assertEqual(state['coop_records']['peer']['phase'], 86)
        p.p.words.assert_called_once()
        p.p.write_words.assert_not_called()

    def test_jp_sample_does_not_claim_ex_coop_layout(self):
        from arcade_profiles import JP
        p = Peer.__new__(Peer)
        p.profile = JP
        p.guard = Mock()
        p.p = Mock()
        p.p.words.return_value = (1, 8020, 8020, 2, 0xffffffff, 0xffffffff,
                                  3, 3, 768, 32, 1, 0, 0)
        state = p.state()
        self.assertEqual(state['game_link_counter'], 1)
        self.assertNotIn('coop_records', state)
        self.assertEqual(len(p.p.words.call_args.args[0]), 13)
