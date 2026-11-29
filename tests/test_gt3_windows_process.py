"""Windows GT3 whole-job lifetime contracts; all synthetic, no guest writes."""
import unittest
from unittest.mock import Mock

from platforms.windows_cohort import QualificationCohort, CleanupUnconfirmed
from platforms.windows_gt3_process import OwnedGt3Process
from platforms.windows_launch import LaunchPlan
from platforms.process import ProcessIdentity
from pathlib import Path
from research.gt3.disposable_supervisor import DisposableGt3Supervisor, SupervisorFault


class OwnedWindowsGt3Tests(unittest.TestCase):
    def setUp(self):
        self.ports=(28011,28012,28013)
        self.plans=tuple(LaunchPlan(('emulator.exe',),Path(f'cabinet_{i}'),port)
                         for i,port in enumerate(self.ports))
        self.jobs=[Mock() for _ in self.ports]
        self.ids=[ProcessIdentity(i+100,123+i,'windows-filetime') for i in range(3)]
        for job,identity in zip(self.jobs,self.ids):
            job.root_identity.return_value=identity
            job.root_exit_code.return_value=None
            job.close.return_value=1
        self.cohort=QualificationCohort('exe',(),preflight=Mock(return_value=self.plans),
            check_profile=Mock(),lock=Mock(),launch=Mock(side_effect=self.jobs),
            connect=Mock(),observe=Mock())
        self.cohort.start()
        self.addCleanup(self.cohort.close)
        self.cabinets=[self.cohort.cabinet_process(port) for port in self.ports]
        self.processes=[OwnedGt3Process(self.cohort, cab) for cab in self.cabinets]

    def test_exit_code_only_after_all_job_members_closed(self):
        a=self.processes[0]
        self.assertIsNone(a.poll())
        self.assertTrue(a.requires_owner_disposal)
        a.terminate()
        self.assertEqual(a.poll(),1)
        self.assertFalse(a.requires_owner_disposal)
        self.jobs[0].close.assert_called_once_with(timeout=5,capture_exit=True)
        self.assertEqual(a.wait(timeout=5),1)
        self.assertNotIn(self.ports[0],self.cohort._jobs)

    def test_root_exits_but_descendant_job_still_gets_disposed(self):
        p=self.processes[0]
        self.jobs[0].root_exit_code.return_value=7
        self.assertEqual(p.poll(),7)
        self.assertTrue(p.requires_owner_disposal)
        p.terminate()
        self.jobs[0].close.assert_called_once_with(timeout=5,capture_exit=True)
        self.assertFalse(p.requires_owner_disposal)

    def test_dispose_does_not_release_cohort_profile_lease(self):
        p=self.processes[0]
        locks=tuple(self.cohort._locks.values())
        p.kill()
        self.assertEqual(set(locks),set(self.cohort._locks.values()))
        self.assertEqual(len(self.cohort._jobs),2)
        self.assertEqual(self.cohort.state,'running')

    def test_second_termination_is_idempotent(self):
        p=self.processes[0]
        p.terminate()
        p.kill()
        self.jobs[0].close.assert_called_once()

    def test_wrong_foreign_or_stale_cabinet_does_not_terminate(self):
        other=QualificationCohort('exe',(),preflight=Mock(return_value=self.plans),
            check_profile=Mock(),lock=Mock(),launch=Mock(),connect=Mock(),observe=Mock())
        with self.assertRaises(ValueError):
            OwnedGt3Process(other,self.cabinets[0])
        self.jobs[0].close.assert_not_called()
        self.cohort._jobs[self.ports[0]]=Mock()
        with self.assertRaises(CleanupUnconfirmed):
            self.processes[0].terminate()
        self.jobs[0].close.assert_not_called()
        self.cohort._jobs[self.ports[0]]=self.jobs[0]

    def test_uncertain_job_disposal_blocks_same_port(self):
        p=self.processes[0]
        self.jobs[0].close.side_effect=OSError('job still active')
        with self.assertRaisesRegex(CleanupUnconfirmed,'job still active'):
            p.terminate()
        self.assertIn(self.ports[0],self.cohort._blocked)
        self.assertIn(self.ports[0],self.cohort._jobs)
        with self.assertRaises(CleanupUnconfirmed):
            p.terminate()
        self.jobs[0].close.side_effect=None

    def test_unexpected_root_exit_supervisor_stops_all_jobs_before_host(self):
        host=Mock()
        for job in self.jobs:
            job.close.return_value=13
        supervisor=DisposableGt3Supervisor(host,self.processes)
        self.jobs[0].root_exit_code.return_value=88
        with self.assertRaisesRegex(SupervisorFault,'exited unexpectedly'):
            supervisor.check()
        self.assertEqual(supervisor.dispose()['all_guest_processes_exited'],True)
        for job in self.jobs:
            job.close.assert_called_once_with(timeout=5,capture_exit=True)
        host.close_after_all_guest_processes_exit.assert_called_once_with(verified_all_exited=True)
        self.assertFalse(self.cohort._jobs)

    def test_failure_cleanup_retains_host_without_detachment(self):
        host=Mock()
        supervisor=DisposableGt3Supervisor(host,self.processes)
        self.jobs[1].close.side_effect=OSError('job refused')
        with self.assertRaises(CleanupUnconfirmed):
            supervisor.dispose()
        host.close_after_all_guest_processes_exit.assert_not_called()
        self.assertIn(self.ports[1],self.cohort._blocked)
        self.jobs[1].close.side_effect=None

    def test_supervisor_with_three_jobs_requires_all_three(self):
        host=Mock()
        supervisor=DisposableGt3Supervisor(host,self.processes)
        supervisor.dispose()
        self.assertEqual(len(self.cohort._jobs),0)
        self.assertEqual([p.poll() for p in self.processes],[1,1,1])
        host.close_after_all_guest_processes_exit.assert_called_once_with(verified_all_exited=True)

if __name__=='__main__':
    unittest.main()
