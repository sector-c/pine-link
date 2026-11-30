"""Policy-only Windows Cabinet Manager relay-selection tests; no native VMs."""
import unittest
from unittest.mock import patch

from arcade_profiles import EX, JP
import cabinet_ex_relay as er


class TestCabinetExRelay(unittest.TestCase):
    def test_ex_explicit_opt_in_passes_exact_profile_and_phase89(self):
        relay = er.make_relay('ex', phase89=True)
        with patch.object(er, 'run', return_value={'done': True}) as runner:
            result = relay(('p1','p2'), 'private-test-evidence', 180, profile=EX, cold=True)
        self.assertEqual(result, {'done': True})
        runner.assert_called_once_with(('p1', 'p2'), 'private-test-evidence', 180,
                                       profile=EX, cold=True, phase89_barrier=True)

    def test_default_ex_and_jp_explicitly_disable_barrier(self):
        for revision, profile in (('ex', EX), ('jp', JP)):
            with self.subTest(revision=revision), patch.object(er, 'run') as runner, \
                 patch.dict('os.environ', {'COBRA_EXPERIMENT_PHASE89_BARRIER': '1'}):
                er.make_relay(revision)((), 'evidence', 90, profile=profile, cold=True)
                self.assertFalse(runner.call_args.kwargs['phase89_barrier'])

    def test_jp_rejects_phase89_before_any_network_connection(self):
        with patch.object(er, 'run') as runner:
            with self.assertRaisesRegex(ValueError, 'EX only'):
                er.make_relay('jp', phase89=True)
            runner.assert_not_called()

    def test_rejects_invalid_policy_and_unknown_revision(self):
        for revision, phase89 in (('ex', 1), ('jp', '1'), ('unknown', False), ('ex', None)):
            with self.subTest(revision=revision, phase89=phase89), self.assertRaises(ValueError):
                er.make_relay(revision, phase89=phase89)

    def test_rejects_mismatched_runtime_revision_and_non_cold_startup(self):
        relay = er.make_relay('ex', phase89=True)
        with patch.object(er, 'run') as runner:
            with self.assertRaisesRegex(RuntimeError, 'revision differs'):
                relay((), 'evidence', 10, profile=JP, cold=True)
            with self.assertRaisesRegex(RuntimeError, 'cold startup'):
                relay((), 'evidence', 10, profile=EX, cold=False)
            runner.assert_not_called()

    def test_disabled_cannot_be_overridden_by_environment(self):
        relay = er.make_relay('ex', phase89=False)
        with patch.dict('os.environ', {'COBRA_EXPERIMENT_PHASE89_BARRIER': '1'}), \
             patch.object(er, 'run') as runner:
            relay((), 'evidence', 60, profile=EX, cold=True)
            self.assertIs(runner.call_args.kwargs['phase89_barrier'], False)

if __name__ == '__main__':
    unittest.main()


class WindowsFlagContractTests(unittest.TestCase):
    def test_cli_switch_requires_relay_and_confirmation(self):
        import cabinet_launch
        from contextlib import redirect_stderr
        import io
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            cabinet_launch.main(['--confirm-experimental-launch', '--experimental-ex-phase89-barrier'])
        self.assertNotEqual(caught.exception.code, 0)

    def test_cli_opt_in_forwards_only_when_confirmed(self):
        import cabinet_launch
        with patch.object(cabinet_launch, 'run_windows') as runner:
            result = cabinet_launch.main(['--confirm-experimental-launch', '--relay',
                                         '--confirm-experimental-relay',
                                         '--experimental-ex-phase89-barrier'])
        self.assertEqual(result, 0)
        self.assertTrue(runner.call_args.kwargs['ex_phase89'])
