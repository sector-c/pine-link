"""Reader uses the hub's one PINE socket; no bridge subprocess is spawned."""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import socket
import tempfile
import threading
import unittest

from arcade_profiles import EX, JP
from hub.arbitration import ArbitrationState, ProtocolChoice
from hub.manager import HubManager, EndpointState
from hub.node import ProcessIdentity
from hub.reader_auto import ReaderAuto
from hub.reader_lease import HubReaderDriver
from protocol_registry import load
from tests.hub_synthetic_backend import SyntheticHubBackend


IDENTITY = ProcessIdentity(321, 999, 'test-boot')


def selected_ex():
    permission = load(Path(__file__).resolve().parents[1] /
                      'protocols/cobra.ex.reader.protocol').reader
    choice = ProtocolChoice.from_arcade(EX, reader=permission)
    return choice, ArbitrationState(choice, 1, None, None, False)


class ReaderBackend(SyntheticHubBackend):
    observation_only = True
    @staticmethod
    def process_identity(pid):
        return IDENTITY if pid == IDENTITY.pid else None


class Peer:
    def __init__(self):
        self.pin_count = 0
        self.unpin_count = 0
        self.closes = 0
        self.pinned = False
    def connection_snapshot(self):
        return (7, IDENTITY.pid)
    def pin_connection(self, epoch):
        assert epoch == 7 and not self.pinned
        self.pinned = True
        self.pin_count += 1
    def unpin_connection(self, epoch):
        assert epoch == 7 and self.pinned
        self.pinned = False
        self.unpin_count += 1
    def close(self):
        self.closes += 1
    def connection_is_pinned(self, epoch):
        return epoch == 7 and self.pinned


class FakeBridge:
    used_clients = []
    captured_options = []
    def __init__(self, peer, reader, epoch, **kwargs):
        assert epoch == 7
        self.used_clients.append(peer)
        self.captured_options.append(kwargs)
        self.initial_handshake_logged = False
    def step(self):
        self.initial_handshake_logged = True


class HubLeaseTests(unittest.TestCase):
    def setUp(self):
        self.peer = Peer()
        self.choice, self.selection = selected_ex()
        self.hub = HubManager(
            ('28011',), client_factory=lambda _: self.peer,
            backend=ReaderBackend(), identity_provider=ReaderBackend.process_identity,
            registry_provider=lambda: None, reader_qualification=True)
        self.addCleanup(self.hub.close)
        entry = self.hub._endpoints['28011']
        entry.info = (('nm00021', 'test', 'v'), 0)
        entry.generation = 3
        entry.connection_epoch = 7
        entry.process = IDENTITY
        entry.choice = self.choice
        entry.observed_identity = self.choice.identity
        entry.protocol_id = self.choice.id
        entry.engine = self.choice.engine
        entry.match = 'observation-only'
        entry.protocol_relation = 'selected'
        self.hub._arbiter.selected = self.choice
        self.token = entry.token()

    def driver(self):
        session = SimpleNamespace(slot=1, endpoint='28011', token=self.token,
                                  protocol_id='cobra.ex', adapter_id='sanwa_c1231lr')
        return HubReaderDriver(session)

    def test_single_hub_client_is_pinned_and_released(self):
        driver = self.driver()
        sid = self.hub.start_reader_session('28011', driver, expected_token=self.token)
        self.assertIs(driver.client, self.peer)
        self.assertEqual(self.peer.pin_count, 1)
        self.assertEqual(self.hub.snapshot()[0].session, sid)
        self.hub._discover()  # no second probe or connection while leased
        self.assertEqual(self.peer.pin_count, 1)
        self.assertTrue(self.hub.stop_session(sid))
        self.assertEqual(self.peer.unpin_count, 1)
        self.assertEqual(self.peer.closes, 1)

    def test_unauthorized_identity_and_stale_generation_are_denied(self):
        driver = self.driver()
        with self.assertRaises(ValueError):
            self.hub.start_reader_session('28011', driver,
                                          expected_token=replace(self.token, generation=99))
        self.hub._endpoints['28011'].observed_identity = ('wrong',)
        with self.assertRaises(ValueError):
            self.hub.start_reader_session('28011', driver, expected_token=self.token)
        self.assertEqual(self.peer.pin_count, 0)

    def test_reader_opt_in_required_even_for_fingerprinted_arcade(self):
        self.hub._reader_qualification = False
        with self.assertRaises(ValueError):
            self.hub.start_reader_session('28011', self.driver(), expected_token=self.token)

    def test_worker_receives_exact_hub_peer_and_quiesces_before_release(self):
        FakeBridge.used_clients.clear()
        FakeBridge.captured_options.clear()
        driver = self.driver()
        driver.session.socket = Path('/unused-model.sock')
        with patch('hub.reader_lease.HubReaderDriver._connect_model', return_value=SimpleNamespace(close=lambda:None)), \
             patch('arcade_profiles.identify', return_value=EX), \
             patch('hub.reader_lease.OwnerBridge', FakeBridge):
            sid = self.hub.start_reader_session('28011', driver, expected_token=self.token)
            driver.start()
            self.assertTrue(driver.handshake.wait(timeout=2))
            self.assertTrue(driver.poll((self.peer,)))
            self.assertTrue(self.hub.stop_session(sid))
        self.assertTrue(driver.done.is_set())
        self.assertFalse(driver.worker.is_alive())
        self.assertEqual(FakeBridge.used_clients, [self.peer])
        self.assertEqual(len(FakeBridge.captured_options), 1)
        self.assertEqual(FakeBridge.captured_options[0]['profile_id'], 'cobra.ex')
        self.assertIs(FakeBridge.captured_options[0]['enable_iop_uart_tx_budget'], True)
        self.assertEqual(self.peer.unpin_count, 1)


    def test_jp_worker_uses_pinned_hub_peer_and_enabled_verified_tx_patch(self):
        permission = load(Path(__file__).resolve().parents[1] /
                          'protocols/cobra.jp.reader.protocol').reader
        choice = ProtocolChoice.from_arcade(JP, reader=permission)
        entry = self.hub._endpoints['28011']
        entry.choice = choice
        entry.observed_identity = choice.identity
        entry.protocol_id = choice.id
        entry.engine = choice.engine
        self.hub._arbiter.selected = choice
        self.token = entry.token()
        session = SimpleNamespace(slot=1, endpoint='28011', token=self.token,
                                  protocol_id='cobra.jp', adapter_id='sanwa_c1231lr')
        driver = HubReaderDriver(session)
        driver.session.socket = Path('/unused-model.sock')
        FakeBridge.used_clients.clear()
        FakeBridge.captured_options.clear()
        with patch('hub.reader_lease.HubReaderDriver._connect_model',
                   return_value=SimpleNamespace(close=lambda:None)), \\
             patch('arcade_profiles.identify', return_value=JP), \\
             patch('hub.reader_lease.OwnerBridge', FakeBridge):
            sid = self.hub.start_reader_session('28011', driver, expected_token=self.token)
            driver.start()
            self.assertTrue(driver.handshake.wait(timeout=2))
            self.assertTrue(self.hub.stop_session(sid))
        self.assertTrue(driver.done.is_set())
        self.assertEqual(FakeBridge.used_clients, [self.peer])
        self.assertEqual(len(FakeBridge.captured_options), 1)
        self.assertEqual(FakeBridge.captured_options[0]['profile_id'], 'cobra.jp')
        self.assertIs(FakeBridge.captured_options[0]['enable_iop_uart_tx_budget'], True)
        self.assertEqual(self.peer.unpin_count, 1)

    def test_worker_fault_reaches_hub_before_session_is_released(self):
        from research.loco.stock_uart_bridge_probe import BridgeRejected

        class FaultBridge(FakeBridge):
            last_command = 0x53
            last_reply_command = 0x7A
            step_phase = 'publish-reader-reply'
            def step(self):
                raise BridgeRejected('reader reply blocked by guest-owned EE queue')

        driver = self.driver()
        with patch('hub.reader_lease.HubReaderDriver._connect_model',
                   return_value=SimpleNamespace(close=lambda: None)), \
             patch('arcade_profiles.identify', return_value=EX), \
             patch('hub.reader_lease.OwnerBridge', FaultBridge):
            sid = self.hub.start_reader_session('28011', driver, expected_token=self.token)
            driver.start()
            self.assertTrue(driver.done.wait(timeout=2))
            with patch.object(self.hub, '_discover'), patch.object(self.hub, '_arbitrate'):
                self.hub.tick()
        events = self.hub.drain_events()
        fault = next(e for e in events if e.kind == 'session_faulted')
        self.assertEqual(fault.session, sid)
        self.assertIn('BridgeRejected: reader reply blocked', fault.detail)
        self.assertIn('phase=publish-reader-reply', fault.detail)
        self.assertIn('last_command=0x53', fault.detail)
        self.assertIn('last_reply=0x7A', fault.detail)
        self.assertEqual(self.hub.snapshot()[0].session, 0)
        self.assertEqual(self.peer.unpin_count, 1)

    def test_new_pine_epoch_cannot_rearm_same_emulator_process(self):
        sid = self.hub.start_reader_session('28011', self.driver(), expected_token=self.token)
        self.assertTrue(self.hub.stop_session(sid))
        entry = self.hub._endpoints['28011']
        entry.info = (('nm00021', 'test', 'v'), 0)
        entry.generation = 4
        entry.connection_epoch = 8
        entry.process = IDENTITY
        entry.choice = self.choice
        entry.observed_identity = self.choice.identity
        entry.protocol_id = self.choice.id
        entry.engine = self.choice.engine
        entry.match = 'observation-only'
        entry.protocol_relation = 'selected'
        self.token = entry.token()
        with patch.object(self.peer, 'connection_snapshot', return_value=(8, IDENTITY.pid)):
            with self.assertRaisesRegex(RuntimeError, 'restart required'):
                self.hub.start_reader_session('28011', self.driver(), expected_token=self.token)
        self.assertEqual(self.peer.pin_count, 1)


class FakeModel:
    def __init__(self, command):
        self.command = command
        self.code = None
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.socket.bind(command[1])
        self.socket.listen(1)
    def poll(self):
        return self.code
    def terminate(self):
        self.code = -15
        self.socket.close()
    def wait(self, timeout):
        return self.code


class AutoIntegrationTests(unittest.TestCase):
    def test_reader_auto_leases_existing_client_and_does_not_spawn_bridge(self):
        with tempfile.TemporaryDirectory() as root:
            processes = []
            client = Peer()
            selected, selection = selected_ex()
            token = SimpleNamespace()  # real node token populated below
            node = EndpointState(endpoint='/tmp/pcsx2-lease-test.sock',
                address='/tmp/pcsx2-lease-test.sock', slot=1, generation=3,
                info=(('nm00021', 'test', 'v'), 0), connection_epoch=7,
                process=IDENTITY, match='observation-only', protocol_id='cobra.ex',
                engine='system2x6-observe-v1', observed_identity=selected.identity,
                protocol_relation='selected')
            class LeaseHub:
                sid = 5
                driver = None
                def start_reader_session(self, endpoint, driver, *, expected_token):
                    assert endpoint == node.endpoint and expected_token == node.token
                    self.driver = driver
                    driver.bind(client, expected_token)
                    return self.sid
                def lease_current(self, sid, expected_token):
                    return sid == self.sid
                def stop_session(self, sid):
                    self.driver.close((client,))
                    return True
            hub = LeaseHub()
            def spawn(command, **kwargs):
                self.assertNotIn('--pine', command)
                model = FakeModel(command)
                processes.append(model)
                return model
            notices = []
            mgr = ReaderAuto('/bin/true', Path(root)/'cards', popen=spawn,
                             process_identity=lambda pid:IDENTITY,
                             hub=hub, notice=notices.append)
            FakeBridge.used_clients.clear()
            with patch('arcade_profiles.identify', return_value=EX), \
                 patch('hub.reader_lease.OwnerBridge', FakeBridge):
                mgr.advance((node,), selection)
                self.assertEqual(len(processes), 1)
                mgr.advance((node,), selection)
                self.assertIsNotNone(hub.driver)
                self.assertTrue(hub.driver.handshake.wait(timeout=2))
                mgr.advance((replace(node, session=hub.sid),), selection)
                self.assertTrue(mgr.active[node.endpoint].authenticated)
                self.assertEqual(len(processes), 1)
                mgr.advance((replace(node, session=hub.sid, info=(node.info[0], 2)),), selection)
                self.assertFalse(mgr.active)
                self.assertTrue(hub.driver.done.is_set())
                self.assertEqual(FakeBridge.used_clients, [client])
                self.assertTrue(any('READER CONNECTED' in n for n in notices))
            mgr.close()


class ReaderFaultRecoveryTests(unittest.TestCase):
    def test_fault_survives_rediscovery_and_requires_new_process(self):
        selected, selection = selected_ex()
        now = [10.0]
        node = EndpointState(endpoint='28011', address='28011', slot=1,
            generation=3, info=(('nm00021', 'test', 'v'), 0),
            connection_epoch=7, process=IDENTITY, match='observation-only',
            protocol_id='cobra.ex', engine='system2x6-observe-v1',
            observed_identity=selected.identity, protocol_relation='selected')
        identity = [IDENTITY]
        notices = []
        with tempfile.TemporaryDirectory() as root:
            manager = ReaderAuto(None, Path(root)/'cards', host_platform='win32',
                clock=lambda: now[0], hub=SimpleNamespace(lease_current=lambda *args: False),
                process_identity=lambda pid: identity[0], notice=notices.append)
            # Use Windows-format process evidence; transport generation changes
            # but the PID and creation time remain identical.
            identity[0] = replace(IDENTITY, boot_id='windows-filetime')
            node = replace(node, process=identity[0])
            handshake = threading.Event()
            handshake.set()
            done = threading.Event()
            done.set()
            driver = SimpleNamespace(handshake=handshake, done=done,
                error=RuntimeError('original failure'), failure_detail='phase=sample-tx original failure',
                model_connected=True)
            reader = SimpleNamespace(poll=lambda: 0)
            log_path = Path(root)/'bridge.log'
            log_path.touch()
            with log_path.open('w') as log:
                old = SimpleNamespace(endpoint=node.endpoint, token=node.token,
                    slot=1, protocol_id='cobra.ex', adapter_id='sanwa_c1231lr',
                    lease_sid=1, lease_driver=driver, reader=reader, bridge=None,
                    authenticated=False, detach_requested=False, failure_reported=False,
                    log_path=log_path, log_offset=0, log_pending='', log_file=log,
                    run_dir=SimpleNamespace(cleanup=lambda: None))
                manager.active[node.endpoint] = old
                manager.last_attempt[node.endpoint] = node.token
                manager.attempted_processes.add(node.process)
                rediscovered = replace(node, generation=4, connection_epoch=8)
                with patch.object(manager, '_spawn') as spawn:
                    manager.advance((rediscovered,), selection)
                    self.assertNotIn(node.endpoint, manager.active)
                    now[0] += 4
                    manager.advance((rediscovered,), selection)
                    manager.advance((replace(rediscovered, generation=5, connection_epoch=9),), selection)
                    spawn.assert_not_called()
                    self.assertEqual(sum('READER BRIDGE ERROR' in n for n in notices), 1)
                    self.assertTrue(any('original failure' in n for n in notices))
                    self.assertEqual(sum('READER RESTART REQUIRED' in n for n in notices), 1)
                    identity[0] = replace(identity[0], start_ticks=identity[0].start_ticks+1)
                    fresh = replace(rediscovered, process=identity[0], generation=6, connection_epoch=10)
                    manager.advance((fresh,), selection)
                    spawn.assert_called_once_with(fresh, selection)
            manager.active.clear()
            manager.close()


class ModelFailureLogTests(unittest.TestCase):
    def test_model_failure_emits_only_sanitized_exception_class_once(self):
        notices = []
        with tempfile.TemporaryDirectory() as root:
            mgr = ReaderAuto(None, Path(root)/'cards', host_platform='win32',
                             notice=notices.append)
            path = Path(root)/'bridge.log'
            path.write_text('READER MODEL FAILED: OSError\n'
                            'unrelated private text\n'
                            'READER MODEL FAILED: OSError\n', encoding='utf-8')
            session = SimpleNamespace(slot=1, protocol_id='cobra.ex',
                log_path=path, log_offset=0, log_pending='',
                authenticated=False, model_failure_reported=False)
            mgr._read_log(session)
            mgr._read_log(session)
            self.assertEqual(notices, ['READER MODEL FAILED slot=1: OSError'])
            mgr.close()


class RegistryRevocationTests(unittest.TestCase):
    def test_revoked_or_missing_protocol_cannot_start_or_remain_leased(self):
        choice, selected = selected_ex()
        good = SimpleNamespace(id=choice.id, engine=choice.engine, reader=choice.reader)
        entries = {choice.identity: good}
        with tempfile.TemporaryDirectory() as root:
            manager = ReaderAuto(None, Path(root)/'cards', permission_provider=lambda:
                                 SimpleNamespace(entries=entries))
            try:
                self.assertTrue(manager._live_permission(selected))
                entries.clear()
                self.assertFalse(manager._live_permission(selected))
                entries[choice.identity] = SimpleNamespace(id=choice.id,
                    engine=choice.engine, reader=None)
                self.assertFalse(manager._live_permission(selected))
                entries[choice.identity] = good
                self.assertTrue(manager._live_permission(selected))
                manager.permission_provider = lambda: (_ for _ in ()).throw(OSError('registry unavailable'))
                self.assertFalse(manager._live_permission(selected))
            finally:
                manager.close()


if __name__ == '__main__':
    unittest.main()
