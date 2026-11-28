from dataclasses import replace
import unittest
from unittest.mock import Mock, patch
from tests import test_windows_launch
from tests import test_windows_cohort
from platforms.windows_launch import prepare_launches, set_disposable_port
from platforms.windows_cohort import CohortWindowsBackend


class AutomaticProfileTests(unittest.TestCase):
    setUp = test_windows_launch.LaunchPlanTests.setUp
    configure = test_windows_launch.LaunchPlanTests.configure
    plan = test_windows_launch.LaunchPlanTests.plan

    def test_duplicate_old_slots_are_allowed_only_for_automatic_allocation(self):
        self.configure(self.profiles[1], 28011)
        plans = prepare_launches(self.exe, [(p, self.game) for p in self.profiles], automatic_ports=True)
        self.assertEqual([p.port for p in plans], [28011, 28011])
        with self.assertRaises(ValueError):
            self.plan()

    def test_edit_preserves_other_settings_and_line_endings(self):
        ini = self.profiles[0]/'inis'/'PCSX2.ini'
        before = b'\xef\xbb\xbf[EmuCore]\r\nEnablePINE=true\r\nPINESlot = 28011  \r\n[Folders]\r\nMemoryCards=memcards\r\n[Other]\r\nPINESlot=28011\r\n'
        ini.write_bytes(before)
        plan = self.plan()[0]
        set_disposable_port(plan, 49000)
        self.assertEqual(ini.read_bytes(), before.replace(b'PINESlot = 28011', b'PINESlot = 49000'))
        self.assertEqual(self.plan()[0].port, 49000)
        with self.assertRaises(RuntimeError):
            set_disposable_port(plan, 49001)


class AutomaticCohortTests(unittest.TestCase):
    setUp = test_windows_cohort.CohortTests.setUp

    def setup_automatic(self):
        self.cohort._automatic_ports = True
        reservations = Mock()
        reservations.ports = (49000, 49001)
        context = Mock()
        context.__enter__ = Mock(return_value=reservations)
        context.__exit__ = Mock(return_value=False)
        self.cohort._reserve = Mock(return_value=context)
        self.cohort._configure_port = Mock()
        self.assigned = tuple(replace(p, port=port) for p, port in zip(self.plans, reservations.ports))
        self.preflight.side_effect = [self.plans, self.plans, self.assigned]
        return reservations, context

    def test_automatic_handoff_and_collision_refusal(self):
        reservations, context = self.setup_automatic()
        order = Mock()
        order.attach_mock(reservations.release, 'release')
        order.attach_mock(self.launch, 'launch')
        self.cohort.start()
        self.assertEqual(self.cohort.plans, self.assigned)
        self.assertEqual(list(self.cohort._jobs), [49000, 49001])
        self.assertEqual([c[0] for c in order.mock_calls], ['release', 'launch', 'release', 'launch'])
        context.__exit__.assert_called_once()
        self.cohort.discover_owned_listener = Mock(return_value=None)
        self.assertEqual(self.cohort.observe_ownership(), {49000: False, 49001: False})
        self.connect.assert_not_called()
        self.cohort.close()

    def test_automatic_configuration_failure_never_launches(self):
        reservations, context = self.setup_automatic()
        self.cohort._configure_port.side_effect = OSError('edit failed')
        with self.assertRaises(OSError):
            self.cohort.start()
        self.launch.assert_not_called()
        reservations.release.assert_not_called()
        context.__exit__.assert_called_once()
        for lock in self.locks:
            lock.close.assert_called_once_with()

    def test_automatic_plan_drift_never_launches(self):
        reservations, _ = self.setup_automatic()
        self.preflight.side_effect = [self.plans, self.plans, self.plans]
        with self.assertRaisesRegex(RuntimeError, 'allocated launch plan changed'):
            self.cohort.start()
        self.launch.assert_not_called()
        reservations.release.assert_not_called()

    def test_strict_connect_rejects_foreign_peer_before_use(self):
        adapter = CohortWindowsBackend(self.cohort, strict_discovery=True)
        self.cohort.discover_owned_listener = Mock(return_value=self.ids[0])
        self.cohort.classify_peer = Mock(return_value=(self.ids[1], 'external'))
        connection = Mock()
        with patch.object(adapter._base, 'connect', return_value=connection):
            with self.assertRaisesRegex(RuntimeError, 'unverified'):
                adapter.connect('28011')
        connection.close.assert_called_once_with()


class WindowsAdmissionTests(unittest.TestCase):
    def test_default_windows_backend_refuses_managed_session(self):
        from hub.manager import HubManager
        from platforms.windows import WindowsBackend
        from tests.test_win03_hub_ownership import Client
        backend = WindowsBackend()
        client = Client('28011')
        client.connection_process_snapshot = lambda: (client.epoch, None, False)
        hub = HubManager(('28011',), backend=backend, client_factory=lambda _: client,
                         probe=Client.probe, identity_provider=lambda _: None)
        self.addCleanup(hub.close)
        hub.tick()
        self.assertIsNotNone(hub.snapshot()[0].info)
        driver = Mock()
        with self.assertRaisesRegex(RuntimeError, 'observation-only'):
            hub.start_session(('28011',), driver)
        self.assertFalse(client.pinned)
        driver.poll.assert_not_called()
