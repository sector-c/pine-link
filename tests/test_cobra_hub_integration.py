"""Real HubManager lifecycle contract, with fake process and PINE I/O."""
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
try:
    from hub.manager import HubManager
    from hub.discovery import Target
except ImportError:
    HubManager = None
from research.cobra_managed import ManagedDriver, OwnedPair
from tests.test_cobra_managed import Proc


@unittest.skipIf(HubManager is None, 'requires persistent hub baseline')
class HubIntegrationTests(unittest.TestCase):
    def fixture(self, root):
        processes = [Proc(1), Proc(2)]
        pair = OwnedPair(processes)
        clients = {str(port): Mock(endpoint=str(port), armed=False) for port in (28011,28012,28013)}
        probes = []
        def probe(client):
            probes.append(client.endpoint)
            return (('nm00021','test','1'),0)
        hub = HubManager(clients, client_factory=clients.__getitem__, probe=probe,
                         resolver=lambda e: Target(e,('tcp',int(e))))
        entered = threading.Event()
        s = Mock(clients=(clients['28011'],clients['28012']),map=SimpleNamespace(profile='ex'))
        def init(timeout,health,before_write):
            health(); before_write(); return {'revision':'cobra.ex','cabinet_endpoints':['28011','28012']}
        s.initialize.side_effect=init
        def relay(*args,**kwargs):
            entered.set()
            while True:
                pair.check();time.sleep(.001)
        driver = ManagedDriver(pair,root,10,1,startup=lambda _:s,relay=relay)
        return hub,driver,processes,probes,entered

    def test_lease_isolates_pair_and_fault_disposes_peer(self):
        with tempfile.TemporaryDirectory() as root:
            hub,driver,processes,probes,entered=self.fixture(root)
            try:
                hub.tick(); sid=hub.start_session(('28011','28012'),driver)
                probes.clear();hub.tick();self.assertTrue(entered.wait(1))
                self.assertEqual(probes,['28013'])
                self.assertEqual([n.session for n in hub.snapshot()],[sid,sid,0])
                with self.assertRaises(ValueError):hub.start_session(('28011','28013'),Mock())
                processes[0].returncode=7
                deadline=time.monotonic()+2
                while any(n.session==sid for n in hub.snapshot()) and time.monotonic()<deadline:
                    hub.tick();time.sleep(.001)
                self.assertEqual(driver.exit_codes,[7,0]);self.assertFalse(driver.worker.is_alive())
                self.assertFalse(hub.closed);self.assertFalse(hub.cleanup_failed)
                self.assertTrue(any(e.kind=='session_faulted' for e in hub.drain_events()))
            finally:hub.close()

    def test_close_keeps_lease_until_owned_processes_exit(self):
        with tempfile.TemporaryDirectory() as root:
            hub,driver,processes,probes,entered=self.fixture(root)
            try:
                hub.tick();sid=hub.start_session(('28011','28012'),driver);hub.tick()
                self.assertTrue(entered.wait(1))
                original=processes[0].terminate
                def terminate():
                    self.assertEqual([n.session for n in hub.snapshot()][:2],[sid,sid]);original()
                processes[0].terminate=terminate
                self.assertTrue(hub.stop_session(sid))
                self.assertEqual(driver.exit_codes,[0,0]);self.assertEqual([n.session for n in hub.snapshot()],[0,0,0])
            finally:hub.close()
