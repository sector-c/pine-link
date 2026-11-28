"""WIN-05 qualification tests; no game memory access or relay admission."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, MagicMock, patch

from platforms.process import ProcessIdentity
from platforms.windows_cohort import QualificationCohort, CleanupUnconfirmed
from platforms.windows_job import OwnedJob, environment_block, launch_owned_job
from platforms.windows_native import process_identity
from platforms.windows_launch import LaunchPlan, identify_emulator


class LaunchTests(unittest.TestCase):
    def test_case_insensitive_unicode_environment(self):
        self.assertEqual(environment_block({'PATH': '新 folder', 'temp': 'local'},
                         inherited={'Path': 'original', 'SYSTEMROOT': 'C:\\Windows'}),
                         'PATH=新 folder\0SYSTEMROOT=C:\\Windows\0TEMP=local\0\0')
        for bad in ({'A=B': 'v'}, {'A': 'v\0'}, {'A': 1}):
            with self.assertRaises(ValueError):
                environment_block(bad, inherited={})

    def test_directory_discovery_and_ambiguity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            exe = root/'PCSX2X6-qt.exe'
            exe.touch()
            self.assertEqual(identify_emulator(root), exe)
            (root/'pcsx2-qt.exe').touch()
            with self.assertRaises(ValueError):
                identify_emulator(root)
            self.assertEqual(identify_emulator(exe), exe)


class SupervisionTests(unittest.TestCase):
    def setUp(self):
        self.plans = tuple(LaunchPlan(('emulator.exe',), Path(f'profile{i}'), 28011+i)
                           for i in range(2))
        self.jobs = [Mock(pid=i+10) for i in range(3)]
        self.ids = [ProcessIdentity(i+10, i+100, 'windows-filetime') for i in range(3)]
        for job, identity in zip(self.jobs, self.ids):
            job.root_identity.return_value = identity
            job.root_exit_code.return_value = None
        self.locks = [Mock(), Mock()]
        self.launch = Mock(side_effect=self.jobs)
        self.connect = MagicMock()
        self.connection = self.connect.return_value.__enter__.return_value
        self.connection.getpeername.return_value = ('127.0.0.1', 28011)
        self.connection.getsockname.return_value = ('127.0.0.1', 40000)
        self.observe = Mock(return_value=self.ids[0])
        self.cohort = QualificationCohort(
            'exe', (), preflight=Mock(return_value=self.plans),
            check_profile=Mock(), lock=Mock(side_effect=self.locks),
            launch=self.launch, connect=self.connect, observe=self.observe,
            instance_env={self.plans[0].profile: {'TEMP': '独立'}},
            clock=time.monotonic, sleep=lambda _: None)
        self.cohort.start()

    def tearDown(self):
        self.cohort.close()

    def test_instance_environment_and_restart(self):
        self.launch.assert_any_call(self.plans[0].argv, cwd=self.plans[0].profile,
                                    env={'TEMP': '独立'})
        self.launch.assert_any_call(self.plans[1].argv, cwd=self.plans[1].profile)
        with self.assertRaises(RuntimeError):
            self.cohort.restart_instance(28011)
        self.assertEqual(self.cohort.restart_instance(28011, session_detached=True), 12)
        self.jobs[0].close.assert_called_once_with()
        self.jobs[1].close.assert_not_called()
        self.assertFalse(self.cohort.owns_process(self.ids[0]))
        self.assertTrue(self.cohort.owns_process(self.ids[1]))
        self.assertTrue(self.cohort.owns_process(self.ids[2]))
        for lock in self.locks:
            lock.close.assert_not_called()

    def test_uncertain_cleanup_blocks_replacement_and_ownership(self):
        self.jobs[0].close.side_effect = [TimeoutError('live'), None]
        with self.assertRaises(CleanupUnconfirmed):
            self.cohort.restart_instance(28011, session_detached=True)
        self.assertEqual(self.launch.call_count, 2)
        self.assertFalse(self.cohort.owns_process(self.ids[0]))
        self.assertEqual(self.cohort.instance_status()[28011], ('cleanup-unconfirmed', None))
        self.assertTrue(self.cohort.owns_process(self.ids[1]))
        self.cohort.restart_instance(28011, session_detached=True)

    def test_failed_relaunch_leaves_profile_locked_and_retryable(self):
        self.launch.side_effect = [OSError('cannot start'), self.jobs[2]]
        with self.assertRaises(OSError):
            self.cohort.restart_instance(28011, session_detached=True)
        self.assertEqual(self.cohort.instance_status()[28011], ('stopped', None))
        self.assertFalse(self.cohort.owns_process(self.ids[0]))
        self.jobs[1].close.assert_not_called()
        self.locks[0].close.assert_not_called()
        self.assertEqual(self.cohort.restart_instance(28011, session_detached=True), 12)

    def test_configuration_drift_after_stop_blocks_relaunch(self):
        self.cohort._preflight.return_value = self.plans[::-1]
        with self.assertRaisesRegex(RuntimeError, 'plan changed'):
            self.cohort.restart_instance(28011, session_detached=True)
        self.assertEqual(self.launch.call_count, 2)
        self.assertEqual(self.cohort.instance_status()[28011], ('stopped', None))
        self.locks[0].close.assert_not_called()

    def test_crash_and_readiness(self):
        self.cohort.discover_owned_listener = Mock(return_value=self.ids[0])
        self.assertEqual(self.cohort.wait_ready(28011), self.ids[0])
        self.jobs[0].root_exit_code.return_value = 9
        self.jobs[0].root_identity.return_value = None
        self.assertEqual(self.cohort.instance_status()[28011], ('exited', 9))
        with self.assertRaises(RuntimeError):
            self.cohort.wait_ready(28011)
        self.assertEqual(self.cohort.instance_status()[28012], ('running', None))

    def test_readiness_rejects_foreign_peer(self):
        self.cohort.discover_owned_listener = Mock(return_value=self.ids[0])
        self.observe.return_value = self.ids[1]
        with self.assertRaisesRegex(RuntimeError, 'different process'):
            self.cohort.wait_ready(28011)

    def test_readiness_timeout(self):
        self.cohort.discover_owned_listener = Mock(return_value=None)
        self.cohort._clock = Mock(side_effect=[0, 1])
        with self.assertRaises(TimeoutError):
            self.cohort.wait_ready(28011, timeout=.5)


class JobShutdownTests(unittest.TestCase):
    def make_job(self):
        kernel = Mock()
        kernel.TerminateJobObject.return_value = True
        kernel.CloseHandle.return_value = True
        job = OwnedJob((None, None, kernel), 111, 222, 333)
        job.active_count = Mock(return_value=1)
        return job, kernel

    def test_graceful_exit_does_not_force_terminate(self):
        job, kernel = self.make_job()
        def request(_):
            job.active_count.return_value = 0
            return True
        with patch('platforms.windows_job._request_window_close', side_effect=request):
            job.close()
        kernel.TerminateJobObject.assert_not_called()
        self.assertEqual(kernel.CloseHandle.call_count, 2)

    def test_force_is_private_job_only(self):
        job, kernel = self.make_job()
        def terminate(*_):
            job.active_count.return_value = 0
            return True
        kernel.TerminateJobObject.side_effect = terminate
        with patch('platforms.windows_job._request_window_close', return_value=False):
            job.close()
        kernel.TerminateJobObject.assert_called_once_with(111, 1)
        self.assertEqual(kernel.CloseHandle.call_count, 2)

    def test_timeout_keeps_handles(self):
        job, kernel = self.make_job()
        with self.assertRaises(TimeoutError):
            job.close(timeout=0, grace=0)
        kernel.TerminateJobObject.assert_called_once_with(111, 1)
        kernel.CloseHandle.assert_not_called()
        self.assertEqual(job._job, 111)
        self.assertEqual(job._process, 222)


@unittest.skipUnless(sys.platform == 'win32', 'requires native Windows')
class NativeSupervisionTests(unittest.TestCase):
    def wait_until(self, predicate, message):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(.05)
        self.fail(message)

    def test_unicode_argv_and_per_instance_environment(self):
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory).resolve()/'独立 profile'
            profile.mkdir()
            marker = profile/'result.txt'
            job = launch_owned_job(
                [sys.executable, '-c',
                 'import os,sys,pathlib; pathlib.Path(sys.argv[1]).write_text(os.environ["PINELINK_TEST"], encoding="utf-8")',
                 str(marker)], cwd=profile, env={'PINELINK_TEST': '個別 value'})
            try:
                self.wait_until(lambda: job.root_exit_code() is not None, 'child did not exit')
                self.assertEqual(job.root_exit_code(), 0)
                self.assertEqual(marker.read_text(encoding='utf-8'), '個別 value')
            finally:
                job.close()
            self.assertEqual(job.active_count(), 0)

    def test_supervisor_death_closes_private_job(self):
        # The test owns the supervisor and its child; no PID-based termination.
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory).resolve()/'pid.txt'
            code = (
                'import pathlib,sys,time; from platforms.windows_job import launch_owned_job; '
                'job=launch_owned_job([sys.executable,"-c","import time; time.sleep(60)"], cwd=sys.argv[2]); '
                'pathlib.Path(sys.argv[1]).write_text(str(job.pid)); time.sleep(60)')
            parent = subprocess.Popen([sys.executable, '-c', code, str(marker), directory], cwd=root)
            try:
                self.wait_until(lambda: marker.exists() and bool(marker.read_text()), 'child was not launched')
                pid = int(marker.read_text())
                identity = process_identity(pid)
                self.assertIsNotNone(identity)
                parent.terminate()
                parent.wait(timeout=10)
                self.wait_until(lambda: process_identity(pid) != identity,
                                'private child survived supervisor termination')
            finally:
                if parent.poll() is None:
                    parent.terminate()
                    parent.wait(timeout=10)
