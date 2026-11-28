import unittest
import sys
from pathlib import Path
from unittest.mock import Mock, MagicMock

from platforms.process import ProcessIdentity
from platforms.windows_launch import LaunchPlan
from platforms.windows_cohort import QualificationCohort, CleanupUnconfirmed, CohortWindowsBackend


class CohortTests(unittest.TestCase):
    def setUp(self):
        self.plans = tuple(LaunchPlan(('emulator.exe',), Path(f'profile{i}'), 28011+i) for i in range(2))
        self.locks = [Mock(), Mock()]
        self.jobs = [Mock(), Mock()]
        self.ids = [ProcessIdentity(i+1, 10, 'windows-filetime') for i in range(2)]
        for job, identity in zip(self.jobs, self.ids):
            job.root_identity.return_value = identity
        self.preflight = Mock(return_value=self.plans)
        self.check = Mock()
        self.lock = Mock(side_effect=self.locks)
        self.launch = Mock(side_effect=self.jobs)
        self.connect = MagicMock()
        self.observe = Mock(side_effect=self.ids)
        self.cohort = QualificationCohort('exe', (), preflight=self.preflight, check_profile=self.check,
                                          lock=self.lock, launch=self.launch, connect=self.connect,
                                          observe=self.observe)

    def test_start_and_observe(self):
        self.cohort.start()
        self.assertEqual(self.cohort.observe_ownership(), {28011: True, 28012: True})
        self.assertEqual(self.preflight.call_count, 2)
        self.assertEqual(self.check.call_count, 4)
        self.cohort.close()
        self.cohort.close()
        for resource in self.jobs + self.locks:
            resource.close.assert_called_once_with()
        self.assertEqual(self.cohort.state, 'closed')

    def test_lock_failure_never_launches(self):
        self.lock.side_effect = [self.locks[0], BlockingIOError('busy')]
        with self.assertRaises(BlockingIOError): self.cohort.start()
        self.launch.assert_not_called()
        self.locks[0].close.assert_called_once_with()

    def test_plan_drift_never_launches(self):
        self.preflight.side_effect = [self.plans, self.plans[::-1]]
        with self.assertRaisesRegex(RuntimeError, 'plan changed'): self.cohort.start()
        self.launch.assert_not_called()
        for lock in self.locks: lock.close.assert_called_once_with()

    def test_partial_launch_rollback(self):
        self.launch.side_effect = [self.jobs[0], OSError('launch failed')]
        with self.assertRaises(OSError): self.cohort.start()
        self.jobs[0].close.assert_called_once_with()
        for lock in self.locks: lock.close.assert_called_once_with()

    def test_uncertain_cleanup_retains_all_locks_and_retries(self):
        self.cohort.start()
        self.jobs[0].close.side_effect = [TimeoutError('still live'), None]
        with self.assertRaises(CleanupUnconfirmed): self.cohort.close()
        self.assertEqual(self.cohort.state, 'uncertain')
        self.jobs[1].close.assert_called_once_with()
        for lock in self.locks: lock.close.assert_not_called()
        self.cohort.close()
        self.assertEqual(self.cohort.state, 'closed')
        for lock in self.locks: lock.close.assert_called_once_with()

    def test_foreign_endpoint_never_accepted(self):
        self.cohort.start()
        self.observe.side_effect = [self.ids[1]]
        with self.assertRaisesRegex(RuntimeError, 'different process'): self.cohort.observe_ownership()
        self.cohort.close()

    def test_missing_evidence_is_not_ownership(self):
        self.cohort.start()
        self.observe.side_effect = [None, self.ids[1]]
        self.assertEqual(self.cohort.observe_ownership(), {28011: False, 28012: True})
        self.cohort.close()


class NativeCohortTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == 'win32', 'requires native Windows')
    def test_native_cohort_with_synthetic_children(self):
        import socket
        import sys
        import tempfile
        import time
        from platforms.windows_profile import create_private_directory
        from platforms.windows_native import lock_profile

        code = ('import socket,sys; s=socket.socket(); '
                's.bind(("127.0.0.1",int(sys.argv[1]))); s.listen(); '
                '\nwhile True:\n c,_=s.accept(); c.recv(1); c.close()')
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory).resolve()
            roots = [create_private_directory(parent, f'cabinet{i}') for i in range(2)]
            # Ephemeral selection for a synthetic test, not an ownership proof.
            with socket.socket() as a, socket.socket() as b:
                a.bind(('127.0.0.1', 0)); b.bind(('127.0.0.1', 0))
                ports = (a.getsockname()[1], b.getsockname()[1])
            plans = tuple(LaunchPlan((sys.executable, '-c', code, str(port)), root, port)
                          for root, port in zip(roots, ports))
            cohort = QualificationCohort(sys.executable, (), preflight=lambda *_: plans)
            try:
                cohort.start()
                deadline = time.monotonic() + 10
                while not all(cohort.observe_ownership().values()):
                    if time.monotonic() >= deadline:
                        self.fail('synthetic child ownership not established')
                    time.sleep(.05)
                # WIN-03: both actual owned listeners are independently bound
                # to the original Job Object handles, not just their ports.
                adapter = CohortWindowsBackend(cohort)
                self.assertFalse(adapter.capabilities.peer_identity)
                for port, job in cohort._jobs.items():
                    deadline = time.monotonic() + 10
                    while True:
                        with socket.create_connection(('127.0.0.1', port), timeout=1) as conn:
                            observed_pid = adapter.peer_pid(conn)
                        if observed_pid == job.pid:
                            break
                        if time.monotonic() >= deadline:
                            self.fail('owned TCP endpoint not corroborated')
                        time.sleep(.05)
                for root in roots:
                    with self.assertRaises(BlockingIOError):
                        lock_profile(root/'.pinelink-qualification.lock')
                # Close exactly one owned tree while the second remains live.
                first, survivor = (cohort._jobs[port] for port in ports)
                first_identity, survivor_identity = first.root_identity(), survivor.root_identity()
                self.assertNotEqual(first_identity, survivor_identity)
                first.close()
                self.assertFalse(adapter.owns_process(first_identity))
                self.assertTrue(adapter.owns_process(survivor_identity))
                self.assertEqual(survivor.root_identity(), survivor_identity)
                for root in roots:
                    with self.assertRaises(BlockingIOError):
                        lock_profile(root/'.pinelink-qualification.lock')
            finally:
                cohort.close()
            self.assertEqual(cohort.state, 'closed')
            for root in roots:
                lock_profile(root/'.pinelink-qualification.lock').close()
