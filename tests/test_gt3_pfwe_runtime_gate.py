import unittest
from dataclasses import replace

from research.gt3.pfwe_runtime_gate import RuntimeFault, RuntimeGate, Sample


class RuntimeGateTests(unittest.TestCase):
    def setUp(self):
        self.gate = RuntimeGate(7)
        self.sample = Sample(7, 1, 1, 10, 21, True, True)

    def ready(self):
        self.assertEqual(self.gate.observe(self.sample), 'waiting-heartbeat')
        self.sample = replace(self.sample, heartbeat=11)
        self.assertEqual(self.gate.observe(self.sample), 'observed-ready')

    def test_generation_required(self):
        for value in (0, -1, True, 0x100000000):
            with self.assertRaises(ValueError):
                RuntimeGate(value)
        with self.assertRaisesRegex(RuntimeFault, 'generation'):
            self.gate.observe(replace(self.sample, generation=0))

    def test_initial_state_and_handoff_wait(self):
        self.assertEqual(self.gate.observe(Sample(7, 0, 0, 0, 0, False, True)), 'waiting')
        self.assertEqual(self.gate.observe(Sample(7, 2, 2, 0, 21, False, True)), 'waiting')
        self.ready()
        self.assertFalse(self.gate.publication_allowed)

    def test_wrong_handler_cannot_be_ready(self):
        with self.assertRaisesRegex(RuntimeFault, 'handoff'):
            self.gate.observe(replace(self.sample, handler_matches=False))

    def test_lost_generation_is_sticky(self):
        self.ready()
        with self.assertRaisesRegex(RuntimeFault, 'generation'):
            self.gate.observe(replace(self.sample, generation=8))
        with self.assertRaisesRegex(RuntimeFault, 'faulted'):
            self.gate.observe(self.sample)

    def test_thread_replacement_faults(self):
        self.ready()
        with self.assertRaisesRegex(RuntimeFault, 'ownership'):
            self.gate.observe(replace(self.sample, thread=22))

    def test_handoff_regression_faults(self):
        self.ready()
        with self.assertRaisesRegex(RuntimeFault, 'ownership'):
            self.gate.observe(replace(self.sample, handoff=0))

    def test_heartbeat_regression_faults(self):
        self.ready()
        with self.assertRaisesRegex(RuntimeFault, 'regressed'):
            self.gate.observe(replace(self.sample, heartbeat=1))

    def test_paused_or_stalled_worker_not_observed_ready(self):
        self.ready()
        self.assertEqual(self.gate.observe(replace(self.sample, running=False)), 'paused')
        self.assertEqual(self.gate.observe(self.sample), 'waiting-heartbeat')
        self.assertEqual(self.gate.observe(replace(self.sample, heartbeat=12)), 'observed-ready')

    def test_observed_retirement_not_native_delivery(self):
        self.ready()
        self.gate.record_observed_publication(1, replace(self.sample, event_state=1, heartbeat=12))
        self.assertEqual(self.gate.pending, 1)
        self.gate.observe(replace(self.sample, heartbeat=13))
        self.assertEqual(self.gate.last_retired, 1)
        self.assertIsNone(self.gate.pending)
        self.assertFalse(self.gate.native_delivery_proven)
        self.assertFalse(self.gate.publication_allowed)

    def test_unseen_publication_not_retired(self):
        self.ready()
        with self.assertRaisesRegex(RuntimeFault, 'occupied'):
            self.gate.record_observed_publication(1, self.sample)
        self.assertEqual(self.gate.last_retired, 0)

    def test_untracked_occupied_mailbox_faults(self):
        self.ready()
        with self.assertRaisesRegex(RuntimeFault, 'untracked'):
            self.gate.observe(replace(self.sample, event_state=1))

    def test_stop_preserves_pending(self):
        self.ready()
        self.gate.record_observed_publication(1, replace(self.sample, event_state=1, heartbeat=12))
        with self.assertRaisesRegex(RuntimeFault, 'stopping'):
            self.gate.observe(replace(self.sample, stopping=True, heartbeat=13))
        self.assertEqual(self.gate.pending, 1)
        self.assertEqual(self.gate.last_retired, 0)

    def test_stale_id_cannot_replay(self):
        self.ready()
        self.gate.record_observed_publication(1, replace(self.sample, event_state=1, heartbeat=12))
        self.gate.observe(replace(self.sample, heartbeat=13))
        with self.assertRaisesRegex(RuntimeFault, 'stale'):
            self.gate.record_observed_publication(1, replace(self.sample, heartbeat=14, event_state=1))


if __name__ == '__main__':
    unittest.main()
