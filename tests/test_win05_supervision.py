"""WIN-05 qualification tests; no game memory access or relay admission."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, MagicMock

from platforms.process import ProcessIdentity
from platforms.windows_cohort import QualificationCohort, CleanupUnconfirmed
from platforms.windows_job import environment_block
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
            clock=Mock(return_value=0), sleep=Mock())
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
