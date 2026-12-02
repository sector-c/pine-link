"""Fail-closed auto GT3 ownership and stage/connect policy without PCSX2."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from hub.gt3_owned_automation import OwnedGt3Automation


class AutoCohortTests(unittest.TestCase):
    def setUp(self):
        self.staging=Mock()
        self.staging.active=None
        self.staging.stages={}
        self.staging.auto_stage_status=SimpleNamespace(state='idle')
        self.launcher=Mock()
        self.launcher.staging=self.staging
        self.launcher.slots=('/private/A.sock','/private/B.sock','/private/C.sock')
        self.launcher.processes={}
        def launch(i):
            proc=Mock()
            proc.poll.return_value=None
            self.launcher.processes[i]=proc
        self.launcher.launch.side_effect=launch
        self.auto=OwnedGt3Automation(self.launcher)
        self.stop=patch('hub.gt3_owned_automation.stop_owned_processes')
        self.stopped=self.stop.start()
        self.addCleanup(self.stop.stop)

    def test_single_explicit_launch_then_original_ee_auto_connection(self):
        result=self.auto.start((0,1))
        self.assertEqual(result.state,'waiting-for-pause')
        self.launcher.launch.assert_any_call(0)
        self.launcher.launch.assert_any_call(1)
        self.staging.arm_auto_staging.assert_called_once_with(
            self.launcher.slots[:2],operator_confirmed=True)
        self.auto.poll()
        self.staging.connect.assert_not_called()
        self.staging.auto_stage_status=SimpleNamespace(state='staged')
        result=self.auto.poll()
        self.assertEqual(result.state,'connected')
        self.staging.connect.assert_called_once_with(self.launcher.slots[:2])
        self.auto.poll()
        self.staging.connect.assert_called_once()
        self.stopped.assert_not_called()

    def test_never_adopts_running_process_or_existing_stages(self):
        proc=Mock()
        proc.poll.return_value=None
        self.launcher.processes[2]=proc
        with self.assertRaisesRegex(RuntimeError,'fresh owned'):
            self.auto.start((0,1))
        self.staging.stages={'/private/A.sock': object()}
        self.launcher.processes={}
        with self.assertRaisesRegex(RuntimeError,'existing native stage'):
            self.auto.start((0,1))
        self.launcher.launch.assert_not_called()

    def test_bad_membership_rejected_before_launch(self):
        for indices in ((0,), (0,0), (0,3), (), (True,1)):
            with self.subTest(indices=indices),self.assertRaises(ValueError):
                self.auto.start(indices)
        self.launcher.launch.assert_not_called()

    def test_stage_failure_cancels_and_terminates_every_owned_vm(self):
        self.auto.start((0,1))
        self.staging.auto_stage_status=SimpleNamespace(state='failed')
        result=self.auto.poll()
        self.assertEqual(result.state,'failed')
        self.staging.connect.assert_not_called()
        self.staging.stop.assert_called_once_with()
        self.stopped.assert_called_once()
        self.assertEqual(len(self.stopped.call_args.args[0]),2)
        with self.assertRaisesRegex(RuntimeError,'single-use'):
            self.auto.start((0,1))

    def test_expiry_and_generation_invalidation_fail_closed(self):
        for state in ('expired','invalidated'):
            with self.subTest(state=state):
                self.setUp()
                self.auto.start((0,1))
                self.staging.auto_stage_status=SimpleNamespace(state=state)
                self.assertEqual(self.auto.poll().state,'failed')
                self.staging.connect.assert_not_called()

    def test_launch_failure_cleans_partial_process_list(self):
        def fail_second(i):
            if i==1: raise RuntimeError('PCSX2 failed to start')
            p=Mock()
            p.poll.return_value=None
            self.launcher.processes[i]=p
        self.launcher.launch.side_effect=fail_second
        with self.assertRaisesRegex(RuntimeError,'PCSX2 failed'):
            self.auto.start((0,1))
        self.assertEqual(self.auto.status.state,'failed')
        self.stopped.assert_called_once()
        self.assertEqual(len(self.stopped.call_args.args[0]),1)

    def test_guest_exit_before_stage_fails_closed(self):
        self.auto.start((0,1))
        self.launcher.processes[0].poll.return_value=0
        self.assertEqual(self.auto.poll().state,'failed')
        self.staging.connect.assert_not_called()

    def test_uncertain_cleanup_is_not_reported_success(self):
        self.auto.start((0,1))
        self.staging.auto_stage_status=SimpleNamespace(state='failed')
        self.stopped.side_effect=RuntimeError('failed to kill VM')
        with self.assertRaisesRegex(RuntimeError,'cleanup unconfirmed'):
            self.auto.poll()
        self.assertEqual(self.auto.status.state,'cleanup-failed')


if __name__=='__main__':
    unittest.main()
