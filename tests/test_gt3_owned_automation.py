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

    def test_finished_cohort_never_claims_connected_or_reattaches(self):
        self.auto.start((0,1))
        self.staging.auto_stage_status=SimpleNamespace(state='staged')
        self.auto.poll()
        self.assertEqual(self.auto.status.state,'connected')
        self.staging.active=None
        self.assertEqual(self.auto.poll().state,'ended')
        self.staging.connect.assert_called_once()
        with self.assertRaisesRegex(RuntimeError,'single-use'):
            self.auto.start((0,1))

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


class RealStagingIntegrationTests(unittest.TestCase):
    """Full synthetic HubManager -> stable pause -> staged EE -> cohort handoff."""
    def test_auto_handoff_only_after_both_guests_are_paused_and_stable(self):
        from tests.test_hub_gt3_staging import StagingTests
        from research.gt3.hook_transaction import IDENTITY
        fixture=StagingTests('test_transfer_preserves_pin_and_does_not_dispose')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        names=fixture.names
        launcher=Mock()
        launcher.staging=fixture.staging
        launcher.slots=names
        launcher.processes={}
        def launch(i):
            launcher.processes[i]=fixture.procs[names[i]]
        launcher.launch.side_effect=launch
        watcher=OwnedGt3Automation(launcher)
        now=[0.0]
        fixture.staging.autostage.clock=lambda:now[0]
        fixture.staging.autostage.interval=.25
        fixture.staging.autostage.max_wait=12.
        for name in names[:2]:
            fixture.clients[name].metadata=(IDENTITY,0)
        fixture.hub.tick()
        self.assertEqual(watcher.start((0,1)).state,'waiting-for-pause')
        for _ in range(3):
            now[0]+=.3
            fixture.hub.tick()
            fixture.staging.service_auto_staging()
            watcher.poll()
        self.assertIsNone(fixture.staging.active)
        self.assertFalse(fixture.staging.stages)
        for name in names[:2]:
            fixture.clients[name].metadata=(IDENTITY,1)
        for _ in range(10):
            now[0]+=.3
            fixture.hub.tick()
            fixture.staging.service_auto_staging()
            watcher.poll()
            if watcher.status.state=='connected':
                break
        self.assertEqual(watcher.status.state,'connected')
        self.assertIsNotNone(fixture.staging.active)
        self.assertEqual(len(fixture.staging.active[1].nodes),2)
        self.assertEqual(fixture.staging.auto_stage_status.state,'staged')
        fixture.hub.tick()
        self.assertEqual(fixture.staging.active[1].state,'resident')



class EarlyExitCleanupTests(unittest.TestCase):
    def test_failing_owned_autostart_closes_hub_and_stops_owned_process(self):
        """Auto-start runs inside the normal managed hub's finalizer."""
        import tempfile
        from pathlib import Path
        from hub.gt3_cli import _run
        with tempfile.TemporaryDirectory() as folder:
            d=Path(folder)
            exe=d/'pcsx2'
            exe.write_text('exe')
            exe.chmod(0o755)
            iso=d/'gt3.iso'
            iso.write_text('image')
            profiles=(d/'a',d/'b')
            for p in profiles:
                p.mkdir()
            backend=Mock()
            backend.capabilities.managed_launch=True
            backend.capabilities.peer_identity=True
            backend.runtime_slot.side_effect=lambda p:str(p)
            hub=Mock()
            staging=Mock()
            launcher=Mock()
            launcher.processes={0:Mock()}
            launcher.automation.start.side_effect=RuntimeError('launch failure')
            registry=SimpleNamespace(entries={
                ('pbpx-95503','8aa991b0','1.10'):
                SimpleNamespace(engine='gt3-managed-v1',nodes=8)})
            parser=Mock()
            with (
                patch('hub.gt3_cli.get_backend',return_value=backend),
                patch('hub.gt3_cli.scan',return_value=registry),
                patch('hub.gt3_cli.HubManager',return_value=hub),
                patch('hub.gt3_cli.Gt3Staging',return_value=staging),
                patch('hub.gt3_cli.Launcher',return_value=launcher),
                patch('hub.gt3_cli.threading.Thread'),
                patch('hub.gt3_cli.signal.signal'),
                patch('hub.gt3_cli.stop_process') as stop,
            ):
                with self.assertRaisesRegex(RuntimeError,'launch failure'):
                    _run(parser,exe,(iso,iso),profiles,auto_start=True)
                hub.close.assert_called_once_with()
                stop.assert_called_once_with(launcher.processes[0])



if __name__=='__main__':
    unittest.main()
