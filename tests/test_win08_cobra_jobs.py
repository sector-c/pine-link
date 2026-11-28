"""Synthetic Job Object/Cobra lifecycle contract; no native process execution."""
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from platforms.process import ProcessIdentity
from platforms.windows_cohort import QualificationCohort, CleanupUnconfirmed, CohortWindowsBackend
from platforms.windows_job import OwnedJob
from platforms.windows_launch import LaunchPlan
from research.cobra_managed import OwnedPair


class CobraJobTests(unittest.TestCase):
    def setUp(self):
        self.plans = tuple(LaunchPlan(('emulator.exe',), Path(f'profile{i}'), 28011+i)
                           for i in range(2))
        self.jobs = [Mock(pid=i+10) for i in range(4)]
        for i, job in enumerate(self.jobs):
            job.root_identity.return_value = ProcessIdentity(job.pid, i+100, 'windows-filetime')
            job.root_exit_code.return_value = None
            job.close.return_value = 0
        self.locks = [Mock(), Mock()]
        self.cohort = QualificationCohort('exe', (), preflight=Mock(return_value=self.plans),
                                         check_profile=Mock(), lock=Mock(side_effect=self.locks),
                                         launch=Mock(side_effect=self.jobs))
        self.cohort.start()
        self.addCleanup(self.cohort.close)

    def pair(self):
        processes = tuple(self.cohort.cabinet_process(p.port) for p in self.plans)
        return OwnedPair(processes, disposer=self.cohort.dispose_pair)

    def test_dispose_both_jobs_and_reuse_profiles_with_fresh_generations(self):
        pair = self.pair()
        self.assertTrue(self.cohort.validates_cabinet('28011', pair.processes[0]))
        self.assertFalse(self.cohort.validates_cabinet('28012', pair.processes[0]))
        self.assertEqual(pair.dispose(), [0, 0])
        self.assertEqual([p.poll() for p in pair.processes], [0, 0])
        for job in self.jobs[:2]:
            job.close.assert_called_once_with(timeout=15, capture_exit=True)
        for lock in self.locks:
            lock.close.assert_not_called()
        for plan in self.plans:
            self.cohort.restart_instance(plan.port, session_detached=True)
        fresh = self.pair()
        self.assertNotEqual([p.identity for p in pair.processes], [p.identity for p in fresh.processes])
        self.assertEqual(pair.dispose(), [0, 0])
        for job in self.jobs[2:]:
            job.close.assert_not_called()
        self.assertEqual(fresh.dispose(), [0, 0])

    def test_partial_failure_attempts_both_and_retries_only_uncertain_job(self):
        pair = self.pair()
        self.jobs[0].close.side_effect = [TimeoutError('unconfirmed'), 9]
        with self.assertRaises(CleanupUnconfirmed):
            pair.dispose()
        self.assertEqual(self.cohort.instance_status()[28011], ('cleanup-unconfirmed', None))
        self.assertEqual(self.cohort.instance_status()[28012], ('stopped', None))
        self.assertFalse(self.cohort.validates_cabinet('28011', pair.processes[0]))
        self.assertEqual(pair.dispose(), [9, 0])
        self.jobs[1].close.assert_called_once()
        for lock in self.locks:
            lock.close.assert_not_called()

    def test_stale_pair_cannot_dispose_replacement(self):
        pair = self.pair()
        self.cohort.restart_instance(28011, session_detached=True)
        with self.assertRaises(ValueError):
            pair.dispose()
        self.jobs[1].close.assert_not_called()
        self.jobs[2].close.assert_not_called()
        self.assertFalse(self.cohort.validates_cabinet('28011', pair.processes[0]))

    def test_crash_does_not_adopt_replacement_and_disposes_survivor(self):
        pair = self.pair()
        self.jobs[0].root_exit_code.return_value = 9
        self.jobs[0].root_identity.return_value = None
        self.jobs[0].close.return_value = 9
        with self.assertRaises(RuntimeError):
            pair.check()
        self.assertEqual(pair.dispose(), [9, 0])
        self.jobs[1].close.assert_called_once()

    def test_windows_cohort_backend_remains_observation_only(self):
        self.assertTrue(CohortWindowsBackend(self.cohort).observation_only)

    def test_job_capture_exit_before_releasing_handles(self):
        kernel = Mock()
        kernel.CloseHandle.return_value = True
        job = OwnedJob((None, None, kernel), 111, 222, 333)
        job.active_count = Mock(return_value=0)
        job.root_exit_code = Mock(return_value=9)
        self.assertEqual(job.close(capture_exit=True), 9)
        job.root_exit_code.assert_called_once()
        self.assertEqual(job.close(capture_exit=True), 9)
        self.assertEqual(kernel.CloseHandle.call_count, 2)


if __name__ == '__main__':
    unittest.main()
