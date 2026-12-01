"""DA02: fail-closed read-only resident evidence, never write authorization."""
import unittest
from research.gt3.native_session_lifecycle import (
    Evidence, GT3, LifecycleLost, NativeSessionContinuity
)

EXPECTED = dict(
    process_pid=12, process_starttime=444, socket_inode=555,
    identity=GT3, vm_state=0, original_malloc=True,
    proposed_hooks_match=True, resident_prefix_match=True,
    bootstrap_retired=True, server_handler=0x009338D0,
    generation=0x8C21F539, ready=1, handoff=1, thread=21,
    heartbeat=7, returned_id=0, returned_generation=0,
    fault=0, event_state=0,
)

def sample(**updates):
    return Evidence(**(EXPECTED | updates))

def gate(**kwargs):
    return NativeSessionContinuity(
        pid=12, starttime=444, inode=555,
        generation=EXPECTED['generation'], handler=EXPECTED['server_handler'], **kwargs
    )

class LifecycleTests(unittest.TestCase):
    def test_prelink_then_active_and_ack(self):
        lease=gate()
        first=lease.observe(sample(server_handler=0x0026E5C0,
            generation=0, ready=0, handoff=0, thread=0, heartbeat=0))
        self.assertEqual(first.phase, 'installed-prelink')
        after=lease.observe(sample(heartbeat=4))
        self.assertEqual(after.phase, 'active')
        self.assertFalse(after.write_authorized)
        self.assertFalse(after.reset_epoch_proven)
        ack=lease.observe(sample(heartbeat=5,returned_id=1,
                                 returned_generation=EXPECTED['generation']))
        self.assertEqual(ack.last_ack,1)

    def test_same_pid_socket_reset_detected_by_hooks(self):
        lease=gate()
        lease.observe(sample())
        with self.assertRaises(LifecycleLost):
            lease.observe(sample(proposed_hooks_match=False))
        with self.assertRaises(LifecycleLost):
            lease.observe(sample())

    def test_sticky_faults(self):
        mutations=(
            dict(process_pid=13), dict(process_starttime=445),
            dict(socket_inode=556), dict(identity=('other',)*3),
            dict(vm_state=1), dict(original_malloc=False),
            dict(resident_prefix_match=False), dict(bootstrap_retired=False),
            dict(generation=1), dict(thread=2), dict(server_handler=0),
            dict(ready=4), dict(fault=4), dict(event_state=7),
            dict(returned_id=1,returned_generation=0)
        )
        for change in mutations:
            with self.subTest(change=change):
                lease=gate()
                lease.observe(sample())
                with self.assertRaises(LifecycleLost):
                    lease.observe(sample(**change))
                self.assertTrue(lease.failed)

    def test_ack_and_heartbeat_regression(self):
        for change in (dict(heartbeat=9,returned_id=3,
                            returned_generation=EXPECTED['generation']),
                       dict(heartbeat=10,returned_id=2,
                            returned_generation=EXPECTED['generation'])):
            lease=gate()
            lease.observe(sample(heartbeat=10,returned_id=3,
                returned_generation=EXPECTED['generation']))
            with self.assertRaises(LifecycleLost):
                lease.observe(sample(**change))

    def test_gap_sticky(self):
        lease=gate()
        lease.observe(sample())
        with self.assertRaises(LifecycleLost):
            lease.gap('transport gap')
        with self.assertRaises(LifecycleLost):
            lease.observe(sample())

    def test_active_cannot_revert_to_prelink(self):
        lease=gate()
        lease.observe(sample())
        with self.assertRaises(LifecycleLost):
            lease.observe(sample(server_handler=0x0026E5C0,
                generation=0, ready=0, handoff=0, thread=0, heartbeat=0))

    def test_invalid_constructor(self):
        with self.assertRaises(ValueError):
            NativeSessionContinuity(pid=0,starttime=444,inode=555,
                generation=EXPECTED['generation'],handler=EXPECTED['server_handler'])

class DeadlineTests(unittest.TestCase):
    def setUp(self):
        self.now = 10.0
        self.lease = gate(clock=lambda: self.now, max_gap=2, max_stall=5)

    def test_silent_gap_faults_even_if_guest_looks_unchanged(self):
        self.lease.observe(sample())
        self.now += 2
        with self.assertRaisesRegex(LifecycleLost, 'observation deadline'):
            self.lease.observe(sample(heartbeat=8))
        with self.assertRaises(LifecycleLost):
            self.lease.observe(sample(heartbeat=9))

    def test_deadline_without_sample(self):
        self.lease.observe(sample())
        self.now += 2
        with self.assertRaisesRegex(LifecycleLost, 'observation deadline'):
            self.lease.check_deadline()

    def test_unchanged_heartbeat_faults_despite_fresh_samples(self):
        self.lease.observe(sample())
        for _ in range(4):
            self.now += 1
            self.assertFalse(self.lease.observe(sample()).heartbeat_advanced)
        self.now += 1
        with self.assertRaisesRegex(LifecycleLost, 'heartbeat deadline'):
            self.lease.observe(sample())

    def test_progress_renews_only_heartbeat_deadline(self):
        self.assertFalse(self.lease.observe(sample()).heartbeat_advanced)
        for i in range(1, 12):
            self.now += 1
            row = self.lease.observe(sample(heartbeat=7+i))
            self.assertTrue(row.heartbeat_advanced)
            self.assertFalse(row.write_authorized)
            self.assertFalse(row.reset_epoch_proven)

    def test_prelink_does_not_require_worker_progress(self):
        pre = sample(server_handler=0x0026E5C0, generation=0, ready=0,
                     handoff=0, thread=0, heartbeat=0)
        for _ in range(10):
            self.now += 1
            self.assertEqual(self.lease.observe(pre).phase, 'installed-prelink')
        self.now += 1
        self.assertFalse(self.lease.observe(sample()).heartbeat_advanced)

    def test_bad_clock_and_limits(self):
        for bad in (0, -1, float('inf'), float('nan'), True):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                gate(max_gap=bad)
        self.lease.observe(sample())
        self.now -= 1
        with self.assertRaisesRegex(LifecycleLost, 'clock'):
            self.lease.check_deadline()

    def test_malformed_evidence_fails_closed(self):
        for change in (dict(original_malloc=1), dict(bootstrap_retired='yes'),
                       dict(heartbeat=2**32), dict(returned_id=2**32)):
            with self.subTest(change=change), self.assertRaises(LifecycleLost):
                gate().observe(sample(**change))

if __name__ == '__main__':
    unittest.main()
