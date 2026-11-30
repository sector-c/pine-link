"""Non-owning Cobra leases through the common hub, using fake native peers."""
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from arcade_profiles import EX, JP
from hub.cobra_direct import DirectCobraAdmission, DirectCobraDriver
from hub.config import read_settings
from hub.manager import HubManager
from hub.node import ProcessIdentity
from platforms.linux import LinuxBackend
from tests.test_hub_cobra_admission import Client
from tests.test_cobra_managed import Proc


@unittest.skipUnless(sys.platform.startswith('linux'), 'Unix peer fixture')
class DirectHubTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.procs = [Proc(i) for i in (101, 102, 103)]
        self.ids = {p.pid: ProcessIdentity(p.pid, 1, 'boot') for p in self.procs}
        self.clients = {}
        self.paths = []
        for i, p in enumerate(self.procs):
            name = str(self.root / f'pcsx2.sock.{i}')
            sock = socket.socket(socket.AF_UNIX); sock.bind(name); self.addCleanup(sock.close)
            self.paths.append(name)
            self.clients[name] = Client(name, p, EX if i < 2 else JP, 1-i if i < 2 else 0)
        self.a, self.b, self.extra = self.clients.values()
        self.backend = LinuxBackend()
        self.backend.process_identity = self.ids.get
        self.hub = HubManager(self.paths, client_factory=self.clients.__getitem__, probe=Client.info,
                              backend=self.backend, registry_provider=lambda: None, slot_ids=(2,7,8))
        self.addCleanup(self.hub.close)
        self.entered = threading.Event()
        self.runs = []
        self.retention = type('Retention', (), {'new': lambda _: self.root / f'evidence-{len(self.runs)}'})()
        self.admission = DirectCobraAdmission(self.hub, retention=self.retention,
            driver_factory=lambda b,r: DirectCobraDriver(b,r,runner=self.runner))

    def runner(self, peers, health, remaining, seconds, evidence, *, stop, relay, on_arm, expected_order, profile):
        self.assertIs(profile, self.admission.driver.profile)
        self.runs.append((peers, expected_order, seconds))
        health(); self.entered.set()
        while not stop.wait(.01):
            health()

    def start(self):
        self.hub.tick(); sid = self.admission.advance(); self.assertIsNotNone(sid)
        self.hub.tick(); self.assertTrue(self.entered.wait(2)); return sid

    def test_nonowning_lease_reversed_roles_other_protocol_unleased(self):
        sid = self.start()
        self.assertEqual(self.runs[0][1:], ((1,0), None))
        self.assertEqual([r.session for r in self.hub.snapshot()], [sid,sid,0])
        self.assertTrue(all(p.poll() is None for p in self.procs))
        self.assertTrue(self.hub.stop_session(sid))
        self.assertFalse(self.admission.driver.worker.is_alive())
        self.assertIsNone(self.a.pinned); self.assertIsNone(self.b.pinned)
        self.assertTrue(all(p.poll() is None for p in self.procs))
        self.assertFalse(self.a.commands or self.b.commands)

    def test_matching_jp_pair_selected_with_unrelated_ex(self):
        self.a.profile=self.b.profile=JP
        self.extra.profile=EX
        sid=self.start()
        self.assertIs(self.admission.driver.profile, JP)
        self.assertEqual([r.session for r in self.hub.snapshot()], [sid,sid,0])
        self.assertTrue(self.hub.stop_session(sid))

    def test_duplicate_roles_never_leased_until_corrected(self):
        self.a.role = self.b.role
        self.hub.tick(); self.assertIsNone(self.admission.advance())
        self.assertFalse(self.runs); self.assertIsNone(self.a.pinned)
        self.a.role = 1
        self.start()

    def test_three_matching_nodes_are_ambiguous(self):
        self.extra.profile = EX
        self.hub.tick(); self.assertIsNone(self.admission.advance())
        self.assertFalse(self.runs)

    def test_one_survivor_cannot_rearm_both_fresh_can(self):
        sid = self.start(); self.hub.stop_session(sid)
        self.hub.tick(); self.assertIsNone(self.admission.advance())
        self.ids[101] = ProcessIdentity(101,2,'boot')
        self.hub.tick(); self.assertIsNone(self.admission.advance())
        self.ids[102] = ProcessIdentity(102,2,'boot')
        self.hub.tick(); self.assertIsNotNone(self.admission.advance())

    def test_reset_releases_lease_and_suppresses_old_selection(self):
        self.start(); self.assertTrue(self.hub.reset_protocol())
        self.hub.tick(); self.assertIsNone(self.admission.advance())
        self.assertTrue(all(p.poll() is None for p in self.procs))

    def test_generic_arcade_route_still_refuses(self):
        self.hub.tick(); driver=DirectCobraDriver(self.backend,self.retention)
        with self.assertRaisesRegex(ValueError,'arcade observation-only'):
            self.hub.start_session(self.paths[:2],driver)

    def test_unconfirmed_cleanup_retains_pin_and_quarantines(self):
        sid=self.start(); driver=self.admission.driver
        # Simulate a close timeout without waiting six seconds; actual worker
        # is stopped in test cleanup, not by the hub after uncertainty.
        with patch.object(driver,'close',side_effect=RuntimeError('unconfirmed')):
            self.assertFalse(self.hub.stop_session(sid))
        self.assertTrue(all(r.quarantined for r in self.hub.snapshot()[:2]))
        self.assertEqual((self.a.pinned,self.b.pinned),(1,1))
        self.hub.close(); self.assertEqual((self.a.pinned,self.b.pinned),(1,1))
        driver.stop.set(); driver.worker.join(2)
        self.assertFalse(driver.worker.is_alive())
        self.assertTrue(all(p.poll() is None for p in self.procs))

    def test_config_opt_in_and_override(self):
        p=self.root/'hub.ini'; p.write_text('[PiNE.HUB]\ncobra_auto=true\n')
        self.assertTrue(read_settings(p).cobra_auto)
        self.assertFalse(read_settings(p,cobra_auto=False).cobra_auto)
        p.write_text('[PiNE.HUB]\n'); self.assertFalse(read_settings(p).cobra_auto)
