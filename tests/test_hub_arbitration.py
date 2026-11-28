import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock
from types import SimpleNamespace

from hub.config import read_settings
from hub.manager import HubManager
from tests.hub_synthetic_backend import SyntheticHubBackend
from protocol_registry import scan

ROOT = Path(__file__).resolve().parents[1]
GT3 = (('pbpx-95503', '8aa991b0', '1.10'), 0)
TC3 = (('slus-20645', '7290669c', '1.00'), 0)
UNKNOWN = (('pbpx-95503', '00000000', '1.10'), 0)


class Client:
    def __init__(self, endpoint):
        self.endpoint = endpoint
        self.info = None

    def probe(self):
        return self.info

    def close(self):
        pass


class ArbitrationTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.registry = scan(ROOT / 'protocols')
        self.clients = {}
        def factory(name):
            self.clients[name] = Client(name)
            return self.clients[name]
        self.hub = HubManager(('28011', '28012', '28013'), slot_ids=(8, 1, 4),
                              client_factory=factory, backend=SyntheticHubBackend(), probe=Client.probe,
                              clock=lambda: self.now, protocol_grace=5,
                              registry_provider=lambda: self.registry)
        self.addCleanup(self.hub.close)

    def connect(self, a=None, b=None, c=None):
        for client, info in zip(self.clients.values(), (a, b, c)):
            client.info = info
        self.hub.tick()

    def selected(self):
        return self.hub.protocol_snapshot().selected

    def test_first_compatible_and_deterministic_tie(self):
        self.connect(UNKNOWN, (GT3[0], 2), None)
        self.assertIsNone(self.selected())
        self.connect(GT3, TC3, GT3)
        self.assertEqual(self.selected().identity, TC3[0])
        self.assertEqual([n.protocol_relation for n in self.hub.snapshot()],
                         ['different-game', 'selected', 'different-game'])
        self.connect(GT3, TC3, GT3)
        self.assertEqual(sum(e.kind == 'protocol_selected' for e in self.hub.drain_events()), 1)

    def test_first_arrival_lock_and_grace_reconnect(self):
        self.connect(GT3)
        self.connect(GT3, TC3)
        self.assertEqual(self.selected().identity, GT3[0])
        self.connect(None, TC3)
        self.now = 4; self.hub.tick()
        self.assertEqual(self.selected().identity, GT3[0])
        self.connect(GT3, TC3)
        self.assertIsNone(self.hub.protocol_snapshot().empty_since)
        self.connect(None, TC3)
        self.now = 8; self.hub.tick()
        self.assertEqual(self.selected().identity, GT3[0])
        self.now = 9; self.hub.tick()
        self.assertEqual(self.selected().identity, TC3[0])
        kinds = [e.kind for e in self.hub.drain_events()]
        self.assertEqual(kinds.count('protocol_released'), 1)
        self.assertEqual(kinds.count('protocol_selected'), 2)

    def test_manual_reset_switches_even_when_old_game_remains(self):
        self.connect(GT3)
        self.connect(GT3, TC3)
        driver = Mock(); driver.poll.return_value = True
        sid = self.hub.start_session(('28011',), driver)
        token = self.hub.snapshot()[0].token
        self.hub.request_protocol_reset(); self.hub.tick()
        driver.poll.assert_not_called(); driver.close.assert_called_once()
        self.assertFalse(self.hub.lease_current(sid, token))
        self.assertEqual(self.selected().identity, TC3[0])
        self.assertFalse(self.hub.closed)
        self.assertIn('protocol_reset', [e.kind for e in self.hub.drain_events()])

    def test_reset_waits_for_different_game_or_second_reset(self):
        self.connect(GT3)
        self.assertTrue(self.hub.reset_protocol()); self.hub.tick()
        self.assertIsNone(self.selected())
        self.assertEqual(self.hub.snapshot()[0].protocol_relation, 'reset-held')
        self.now = 100; self.hub.tick()
        self.assertIsNone(self.selected())
        self.assertTrue(self.hub.reset_protocol()); self.hub.tick()
        self.assertEqual(self.selected().identity, GT3[0])
        self.hub.reset_protocol(); self.connect()
        self.connect(GT3)
        self.assertEqual(self.selected().identity, GT3[0])

    def test_mixed_lease_and_capacity_rejected(self):
        self.connect(None, TC3)
        self.connect(GT3, TC3, TC3)
        with self.assertRaisesRegex(ValueError, 'does not match'):
            self.hub.start_session(('28011', '28012'), Mock())
        driver = Mock(); driver.poll.return_value = True
        self.hub.start_session(('28012', '28013'), driver)
        # Capacity applies across all leases, not only a single driver.
        self.clients['28011'].info = TC3
        self.hub.tick()
        with self.assertRaisesRegex(ValueError, 'capacity exceeded'):
            self.hub.start_session(('28011',), Mock())

    def test_failed_cleanup_blocks_switch_and_quarantines(self):
        self.connect(GT3, None, GT3)
        self.connect(GT3, TC3, GT3)
        driver = Mock(); driver.close.side_effect = RuntimeError('uncertain')
        self.hub.start_session(('28011', '28013'), driver)
        self.assertFalse(self.hub.reset_protocol())
        self.now = 100; self.hub.tick()
        self.assertEqual(self.selected().identity, GT3[0])
        self.assertTrue(self.hub.protocol_snapshot().blocked)
        self.assertTrue(all(self.hub.snapshot()[i].quarantined for i in (0, 2)))
        self.assertFalse(self.hub.closed)
        with self.assertRaisesRegex(ValueError, 'no available selected protocol'):
            self.hub.start_session(('28012',), Mock())
        self.assertFalse(self.hub.reset_protocol())

    def test_registry_loss_does_not_switch_or_admit(self):
        self.connect(GT3, None)
        self.registry = SimpleNamespace(entries={TC3[0]: self.registry.entries[TC3[0]]}, issues=('GT3 disabled',))
        self.connect(GT3, TC3)
        self.now = 100; self.hub.tick()
        self.assertEqual(self.selected().identity, GT3[0])
        with self.assertRaisesRegex(ValueError, 'does not match'):
            self.hub.start_session(('28011',), Mock())
        self.connect(None, TC3)
        self.now = 105; self.hub.tick()
        self.assertEqual(self.selected().identity, TC3[0])

    def test_live_lease_holds_lock_until_cleanup(self):
        self.connect(GT3)
        driver = Mock(); driver.poll.return_value = True
        sid = self.hub.start_session(('28011',), driver)
        self.connect(None, TC3)
        self.now = 100; self.hub.tick()
        self.assertEqual(self.selected().identity, GT3[0])
        self.hub.stop_session(sid); self.hub.tick()
        self.now = 105; self.hub.tick()
        self.assertEqual(self.selected().identity, TC3[0])

    def test_configurable_grace(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'hub.ini'
            path.write_text('[PiNE.HUB]\nprotocol_grace = 9\n')
            self.assertEqual(read_settings(path).protocol_grace, 9)
            self.assertEqual(read_settings(path, protocol_grace=0).protocol_grace, 0)
            for value in (-1, float('nan'), float('inf')):
                with self.assertRaises(ValueError):
                    read_settings(path, protocol_grace=value)
