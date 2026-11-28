import unittest
from pathlib import Path
from unittest.mock import Mock

from platforms.windows_launch import LaunchPlan
from tools.win02_qualify import run


class QualificationCliTests(unittest.TestCase):
    def setUp(self):
        self.plans = tuple(LaunchPlan(('emulator.exe',), Path(f'profile{i}'), 28011+i) for i in range(2))
        self.preflight = Mock(return_value=self.plans)
        self.cohort = Mock()
        self.factory = Mock(return_value=self.cohort)
        self.cohort.observe_ownership.return_value = {28011: True, 28012: True}
        self.now = 0

    def call(self, **kwargs):
        return run('emulator.exe', (), preflight=self.preflight, cohort_factory=self.factory,
                   clock=lambda: self.now, sleep=self.sleep, **kwargs)

    def sleep(self, seconds):
        self.now += seconds

    def test_default_is_dry_run(self):
        report = self.call()
        self.assertTrue(report['pass'])
        self.assertFalse(report['ownership_observed'])
        self.assertFalse(report['relay_authorized'])
        self.factory.assert_not_called()

    def test_launch_requires_confirmation_and_native_host(self):
        for platform, confirmed in [('win32', False), ('linux', True)]:
            self.assertFalse(self.call(launch=True, confirmed=confirmed, platform=platform)['pass'])
        self.factory.assert_not_called()
        self.preflight.assert_not_called()

    def test_observation_and_confirmed_cleanup(self):
        report = self.call(launch=True, confirmed=True, platform='win32')
        self.assertTrue(report['pass'] and report['cleanup_confirmed'] and report['ownership_observed'])
        self.assertFalse(report['relay_authorized'])
        self.cohort.close.assert_called_once_with()

    def test_timeout_is_not_success(self):
        self.cohort.observe_ownership.return_value = {28011: True, 28012: False}
        report = self.call(launch=True, confirmed=True, platform='win32', timeout=.2)
        self.assertFalse(report['pass'])
        self.assertIn('TimeoutError', report['error'])
        self.cohort.close.assert_called_once_with()

    def test_cleanup_failure_is_not_success(self):
        self.cohort.close.side_effect = RuntimeError('unconfirmed')
        report = self.call(launch=True, confirmed=True, platform='win32')
        self.assertFalse(report['pass'])
        self.assertFalse(report['cleanup_confirmed'])
        self.assertIn('unconfirmed', report['cleanup_error'])

    def test_missing_port_is_not_success(self):
        self.cohort.observe_ownership.return_value = {28011: True}
        report = self.call(launch=True, confirmed=True, platform='win32', timeout=.1)
        self.assertFalse(report['pass'])

    def test_automatic_port_report_uses_assigned_cohort_plans(self):
        from dataclasses import replace
        self.cohort.plans = tuple(replace(p, port=p.port + 100) for p in self.plans)
        self.cohort.observe_ownership.return_value = {28111: True, 28112: True}
        report = self.call(launch=True, confirmed=True, platform='win32', automatic_ports=True)
        self.assertTrue(report['pass'])
        self.assertEqual([p['port'] for p in report['plans']], [28111, 28112])
        self.factory.assert_called_once_with('emulator.exe', (), automatic_ports=True)

    def test_restart_exercise_requires_launch(self):
        report = self.call(exercise_restart=True)
        self.assertFalse(report['pass'])
        self.factory.assert_not_called()

    def test_restart_only_first_generation(self):
        self.cohort.wait_ready.side_effect = ['first-old', 'second', 'first-new', 'second']
        self.cohort.owns_process.return_value = False
        report = self.call(launch=True, confirmed=True, platform='win32', exercise_restart=True)
        self.assertTrue(report['pass'])
        self.assertTrue(report['restart_verified'])
        self.assertEqual(report['restart_port'], 28011)
        self.assertFalse(report['relay_authorized'])
        self.cohort.restart_instance.assert_called_once_with(28011, session_detached=True)
        self.cohort.close.assert_called_once_with()

    def test_restart_rejects_survivor_generation_change(self):
        self.cohort.wait_ready.side_effect = ['first-old', 'second', 'first-new', 'second-new']
        self.cohort.owns_process.return_value = False
        report = self.call(launch=True, confirmed=True, platform='win32', exercise_restart=True)
        self.assertFalse(report['pass'])
        self.assertIn('identity invariant', report['error'])
        self.cohort.close.assert_called_once_with()
