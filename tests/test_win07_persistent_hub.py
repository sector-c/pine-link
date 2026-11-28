"""WIN-07 synthetic lifecycle and console regression (not native qualification)."""
from collections import deque
from types import SimpleNamespace
import signal
import threading
import unittest
from unittest.mock import Mock, patch

from hub.console import ShutdownController, WindowsKeys
from hub.manager import HubManager
from hub.windows_observer import run_owned_hub
from platforms.windows import WindowsBackend
from tests.test_win03_continuity import FullEvidenceBackend, FullEvidenceClient
from tests.test_win03_hub_ownership import Client, identity


class ConsoleTests(unittest.TestCase):
    def test_split_extended_key_never_blocks_or_triggers_reset(self):
        chars = deque(['\xe0'])
        console = SimpleNamespace(kbhit=lambda: bool(chars), getwch=chars.popleft)
        stream = SimpleNamespace(isatty=lambda: True)
        keys = WindowsKeys()
        self.assertEqual(keys.poll(stream=stream, console=console), ())
        chars.extend(['R', 'R', 'Q'])
        self.assertEqual(keys.poll(stream=stream, console=console), ('r', 'q'))

    def test_redirected_input_is_not_consumed(self):
        console = Mock()
        self.assertEqual(WindowsKeys().poll(stream=SimpleNamespace(isatty=lambda: False),
                                            console=console), ())
        console.kbhit.assert_not_called()

    def test_close_event_requests_shutdown_and_waits_for_owner(self):
        shutdown = threading.Event()
        controller = ShutdownController(shutdown, close_timeout=0)
        self.assertFalse(controller._console_event(0))
        self.assertFalse(shutdown.is_set())
        self.assertTrue(controller._console_event(2))
        self.assertTrue(shutdown.is_set())
        self.assertFalse(controller.finished.is_set())
        controller.__exit__(None, None, None)
        self.assertTrue(controller.finished.is_set())

    def test_signal_registration_restored(self):
        shutdown = threading.Event()
        previous = signal.getsignal(signal.SIGINT)
        with patch('hub.console.sys.platform', 'linux'):
            with ShutdownController(shutdown) as controller:
                signal.getsignal(signal.SIGINT)(signal.SIGINT, None)
                self.assertTrue(shutdown.is_set())
            self.assertTrue(controller.finished.is_set())
        self.assertEqual(signal.getsignal(signal.SIGINT), previous)


class StrictEvidenceTests(unittest.TestCase):
    def test_external_windows_evidence_is_never_owned(self):
        observed = identity(17, 42)
        with patch('platforms.windows_peer.observe_peer', return_value=observed):
            self.assertEqual(WindowsBackend().peer_process_evidence(Mock()), (observed, False))
        self.assertTrue(WindowsBackend.observation_only)

    def test_evidence_loss_invalidates_slot_and_replacement_gets_new_generation(self):
        backend = FullEvidenceBackend()
        backend.requires_owned_evidence = True
        clients = {}
        def factory(address):
            clients[address] = FullEvidenceClient(address, backend)
            return clients[address]
        hub = HubManager(('28011', '28012'), backend=backend, client_factory=factory,
                         probe=Client.probe)
        self.addCleanup(hub.close)
        hub.tick()
        old, survivor = hub.snapshot()
        self.assertTrue(old.process_owned)
        clients['28011'].evidence = None, False
        hub.tick()
        offline, still = hub.snapshot()
        self.assertIsNone(offline.info)
        self.assertEqual(still.token, survivor.token)
        new = identity(28011, 101)
        backend.ids[28011] = new
        clients['28011'].epoch += 1
        clients['28011'].evidence = new, True
        hub.tick()
        replacement, still = hub.snapshot()
        self.assertGreater(replacement.generation, old.generation)
        self.assertEqual(replacement.process, new)
        self.assertEqual(still.token, survivor.token)
        with self.assertRaisesRegex(RuntimeError, 'observation-only'):
            hub.start_session(('28011',), Mock(), expected_tokens=(replacement.token,))


class OwnedObserverTests(unittest.TestCase):
    def fixture(self):
        cohort = Mock()
        cohort.state = 'running'
        cohort.plans = [SimpleNamespace(port=28011)]
        cohort.instance_status.return_value = {28011: ('exited', 0)}
        hub = Mock()
        hub.cleanup_failed = False
        hub.snapshot.return_value = [SimpleNamespace(info=None, session=0, quarantined=False)]
        hub.protocol_snapshot.return_value = SimpleNamespace(blocked=False)
        hub.drain_events.return_value = []
        backend = SimpleNamespace(observation_only=True)
        keys = Mock()
        keys.poll.side_effect = [('1',), ('r',), ('q',)]
        return cohort, hub, backend, keys

    def test_restart_reset_quit_keep_one_hub(self):
        cohort, hub, backend, keys = self.fixture()
        factory = Mock(return_value=hub)
        backend_factory = Mock(return_value=backend)
        shutdown = threading.Event()
        run_owned_hub(cohort, shutdown, keys=keys, hub_factory=factory,
                      backend_factory=backend_factory, interval=.001, notify=Mock())
        backend_factory.assert_called_once_with(cohort, strict_discovery=True)
        factory.assert_called_once()
        cohort.restart_instance.assert_called_once_with(28011, session_detached=True)
        hub.reset_protocol.assert_called_once()
        hub.close.assert_called_once()
        self.assertTrue(shutdown.is_set())

    def test_quarantine_prevents_restart(self):
        cohort, hub, backend, keys = self.fixture()
        hub.snapshot.return_value[0].quarantined = True
        run_owned_hub(cohort, threading.Event(), keys=keys, hub_factory=Mock(return_value=hub),
                      backend_factory=Mock(return_value=backend), interval=.001, notify=Mock())
        cohort.restart_instance.assert_not_called()
        hub.close.assert_called_once()

    def test_restart_failure_still_closes_hub(self):
        cohort, hub, backend, keys = self.fixture()
        cohort.restart_instance.side_effect = RuntimeError('cleanup unconfirmed')
        with self.assertRaisesRegex(RuntimeError, 'cleanup unconfirmed'):
            run_owned_hub(cohort, threading.Event(), keys=keys, hub_factory=Mock(return_value=hub),
                          backend_factory=Mock(return_value=backend), interval=.001, notify=Mock())
        hub.close.assert_called_once()
