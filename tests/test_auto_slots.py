"""Slot-free startup, sparse discovery and safe hub-owned retail relay tests."""
import contextlib
import io
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from hub import cli as hub_cli
from hub.config import read_settings, sequential_slots
from hub.legacy_auto import RetailPairAdmission, RetailPairDriver
from hub.manager import HubManager
from pine_link import main as link_main
from protocol_registry import scan
from tests.hub_synthetic_backend import SyntheticHubBackend

ROOT = Path(__file__).resolve().parents[1]
TC3 = (('slus-20645', '7290669c', '1.00'), 0)
GT3 = (('pbpx-95503', '8aa991b0', '1.10'), 0)


class Client:
    def __init__(self, endpoint):
        self.endpoint = endpoint
        self.observed = None
        self.closes = 0

    def probe(self):
        return self.observed

    def close(self):
        self.closes += 1


class FakeRelay:
    starts = 0
    stops = 0

    def __init__(self, profile):
        self.profile = profile

    def ready(self, a, b):
        assert a.endpoint != b.endpoint
        return True

    def run(self, a, b, stop, deadline):
        type(self).starts += 1
        stop.wait(.3)
        type(self).stops += 1


class AutoSlotsTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name) / 'slots.ini'

    def test_default_config_and_overrides(self):
        self.assertEqual(sequential_slots(7651), tuple(str(i) for i in range(7651, 7659)))
        self.assertEqual(sequential_slots(65528)[-1], '65535')
        for n in (0, 65529, -1, 1.5, True, '7651'):
            with self.assertRaises(ValueError):
                sequential_slots(n)
        self.assertEqual(read_settings(self.path, base_slot=28011).endpoints,
                         tuple(str(i) for i in range(28011, 28019)))
        self.assertEqual(read_settings(self.path, endpoints=('7651', '7654', '7658')).endpoints,
                         ('7651', '7654', '7658'))
        self.path.write_text('[PiNE.HUB]\nbase_slot = 31000\n')
        self.assertEqual(read_settings(self.path).endpoints[0], '31000')
        self.assertEqual(read_settings(self.path, base_slot=7651).endpoints[0], '7651')
        self.path.write_text('[PiNE.HUB]\nnode_1 = unix-dir:vm1\nnode_2 =\n')
        self.assertEqual(read_settings(self.path).slot_ids, (1, 3, 4, 5, 6, 7, 8))
        self.assertEqual(read_settings(self.path, base_slot=28011).endpoints[0], '28011')

    def test_config_check_works_without_pine_or_emulators(self):
        for argv, fragments in (
            ([], ("'28011'", "'28018'")),
            (['--slot', '28011'], ("'28011'", "'28018'")),
            (['--slots', '7651', '7654', '7658'], ("'7651'", "'7654'", "'7658'")),
        ):
            with patch.object(hub_cli, 'HubManager') as manager, contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(link_main(argv + ['--check-config']), 0)
                manager.assert_not_called()
            self.assertTrue(all(item in output.getvalue() for item in fragments))

    def test_invalid_cli_inputs(self):
        for flags in (
            ['--slot', '0'], ['--slot', '65529'], ['--slot', 'nope'],
            ['--slots', '0'], ['--slots', '7651', '7651'],
            ['--slots', '7651', '07651'],
            ['--slots', *[str(i) for i in range(7651, 7660)]],
            ['--slots', '7651', '--slot', '7652'],
            ['--slot', '7651', '7652'],
        ):
            with self.subTest(flags=flags), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as err:
                link_main(flags + ['--check-config'])
            self.assertEqual(err.exception.code, 2)

    def test_legacy_explicit_pair_unchanged(self):
        with patch('pine_link.parse_args') as parser, patch('pine_link.Pine') as pine, \
             patch('pine_link.supervise', return_value=0) as supervisor:
            parser.return_value = type('Args', (), dict(check_config=False, list_protocols=False, mode='local',
                seconds=.01, a='28011', b='28012', scan_interval=.5,
                protocol_dir=ROOT/'protocols', cobra_auto=False))()
            self.assertEqual(link_main(['28011', '28012']), 0)
            self.assertEqual(supervisor.call_count, 1)
            self.assertEqual(pine.call_count, 2)

    def test_sparse_hub_admission_and_cleanup(self):
        clients = {str(i): Client(str(i)) for i in range(7651, 7655)}
        clients['7652'].observed = TC3
        clients['7654'].observed = TC3
        hub = HubManager(tuple(clients), client_factory=clients.__getitem__,
                         probe=Client.probe, backend=SyntheticHubBackend(),
                         registry_provider=lambda: scan(ROOT/'protocols'))
        self.addCleanup(hub.close)
        hub.tick()
        self.assertEqual([row.endpoint for row in hub.snapshot() if row.match == 'recognized'],
                         ['7652', '7654'])
        FakeRelay.starts = FakeRelay.stops = 0
        auto = RetailPairAdmission(hub, lambda: scan(ROOT/'protocols'),
                                   engines={'ee-ring-relay-v1': FakeRelay})
        sid = auto.advance()
        self.assertIsNotNone(sid)
        hub.tick()
        for _ in range(100):
            if FakeRelay.starts:
                break
            time.sleep(.005)
        self.assertEqual(FakeRelay.starts, 1)
        self.assertEqual([row.endpoint for row in hub.snapshot() if row.session == sid], ['7652', '7654'])
        self.assertEqual(hub.snapshot()[0].state, 'offline')
        self.assertTrue(hub.stop_session(sid))
        self.assertEqual(FakeRelay.stops, 1)
        self.assertFalse(hub.cleanup_failed)

    def test_gt3_pairs_automatically_through_pine_relay(self):
        clients = {str(i): Client(str(i)) for i in range(7651, 7653)}
        for client in clients.values():
            client.observed = GT3
        hub = HubManager(tuple(clients), client_factory=clients.__getitem__,
                         probe=Client.probe, backend=SyntheticHubBackend(),
                         registry_provider=lambda: scan(ROOT/'protocols'))
        self.addCleanup(hub.close)
        hub.tick()
        self.assertEqual([row.match for row in hub.snapshot()], ['recognized', 'recognized'])
        FakeRelay.starts = FakeRelay.stops = 0
        sid = RetailPairAdmission(hub, lambda: scan(ROOT/'protocols'),
                                  engines={'gt3-pine-relay-v1': FakeRelay}).advance()
        self.assertIsNotNone(sid)
        self.assertTrue(hub.stop_session(sid))
        self.assertFalse(hub.cleanup_failed)

    def test_windows_observation_only_does_not_get_unsafe_generic_writes(self):
        from platforms.process import ProcessIdentity

        class WindowsLike(SyntheticHubBackend):
            observation_only = True
            full_process_evidence = True

        class WinClient(Client):
            def __init__(self, endpoint):
                super().__init__(endpoint)
                self.pinned = None
            def connection_process_snapshot(self):
                return 1, ProcessIdentity(int(self.endpoint), 7, 'windows-filetime'), False
            def pin_connection(self, epoch): self.pinned = epoch
            def unpin_connection(self, epoch): self.pinned = None
            def connection_is_pinned(self, epoch): return self.pinned == epoch

        clients = {str(i): WinClient(str(i)) for i in range(7651, 7653)}
        for client in clients.values():
            client.observed = TC3
        hub = HubManager(tuple(clients), client_factory=clients.__getitem__,
                         probe=Client.probe, backend=WindowsLike(),
                         registry_provider=lambda: scan(ROOT/'protocols'))
        self.addCleanup(hub.close)
        hub.tick()
        # Generic writable admission stays refused on observation-only backends.
        with self.assertRaisesRegex(RuntimeError, 'observation-only'):
            hub.start_session(('7651', '7652'), Mock())
        # The established TC ring engine is admitted through the explicit
        # retail path (the same contract as the working ports launcher).
        FakeRelay.starts = FakeRelay.stops = 0
        auto = RetailPairAdmission(hub, lambda: scan(ROOT/'protocols'),
                                   engines={'ee-ring-relay-v1': FakeRelay})
        sid = auto.advance()
        self.assertIsNotNone(sid)
        self.assertEqual(sorted(s.endpoint for s in hub.snapshot() if s.session == sid), ['7651', '7652'])
        self.assertTrue(hub.stop_session(sid))

    def test_retail_refusal_is_reported_once(self):
        clients = {str(i): Client(str(i)) for i in range(7651, 7653)}
        for client in clients.values():
            client.observed = TC3
        hub = HubManager(tuple(clients), client_factory=clients.__getitem__,
                         probe=Client.probe, backend=SyntheticHubBackend(),
                         registry_provider=lambda: scan(ROOT/'protocols'))
        self.addCleanup(hub.close)
        hub.tick()
        auto = RetailPairAdmission(hub, lambda: scan(ROOT/'protocols'),
                                   engines={'ee-ring-relay-v1': FakeRelay})
        with patch.object(hub, 'start_retail_session', side_effect=RuntimeError('nope')), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertIsNone(auto.advance())
            self.assertIsNone(auto.advance())
        self.assertEqual(output.getvalue().count('RETAIL PAIR admission pending: nope'), 1)

    def test_retail_path_refuses_other_drivers(self):
        clients = {str(i): Client(str(i)) for i in range(7651, 7653)}
        hub = HubManager(tuple(clients), client_factory=clients.__getitem__,
                         probe=Client.probe, backend=SyntheticHubBackend(),
                         registry_provider=lambda: scan(ROOT/'protocols'))
        self.addCleanup(hub.close)
        with self.assertRaisesRegex(ValueError, 'retail pair driver'):
            hub.start_retail_session(('7651', '7652'), Mock(), expected_tokens=())


if __name__ == '__main__':
    unittest.main()
