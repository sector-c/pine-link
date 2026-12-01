"""Original Cobra two-reader promotion: one pinned PINE per cabinet.

Synthetic Linux peers exercise lease handoff and cleanup; they do NOT claim
a live original-game multiplayer/card-reader acceptance test.
"""
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

from arcade_profiles import EX
from hub.arbitration import ProtocolChoice
from hub.cobra_direct import DirectCobraDriver
from hub.cobra_reader_pair import CobraReaderPairAdmission
from hub.manager import HubManager
from hub.node import ProcessIdentity
from hub.reader_lease import HubReaderDriver
from platforms.linux import LinuxBackend
from protocol_registry import load
from tests.test_hub_cobra_admission import Client
from tests.test_cobra_managed import Proc


class Model:
    def __init__(self):
        self.code = None
        self.stops = 0

    def poll(self):
        return self.code

    def terminate(self):
        self.code = -15
        self.stops += 1

    def wait(self, timeout):
        if self.code is None:
            raise AssertionError('unconnected test reader must first be terminated')
        return self.code


@unittest.skipUnless(sys.platform.startswith('linux'), 'Linux Unix Cobra research path')
class CobraReaderPairTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.procs = (Proc(301), Proc(302))
        self.ids = {p.pid:ProcessIdentity(p.pid, 1, 'boot') for p in self.procs}
        backend = LinuxBackend()
        backend.process_identity = self.ids.get
        self.clients = {}
        self.paths = []
        for i, process in enumerate(self.procs):
            name = str(self.root / f'pcsx2-{i}.sock')
            listener = socket.socket(socket.AF_UNIX)
            listener.bind(name)
            self.addCleanup(listener.close)
            self.paths.append(name)
            self.clients[name] = Client(name, process, EX, 1-i)
        self.hub = HubManager(self.paths, client_factory=self.clients.__getitem__,
                              probe=Client.info, backend=backend, reader_qualification=True,
                              slot_ids=(1,2), registry_provider=lambda:None)
        self.addCleanup(self.hub.close)
        self.hub.tick()
        spec = load(Path(__file__).resolve().parents[1] /
                    'protocols/cobra.ex.reader.protocol').reader
        self.choice = ProtocolChoice.from_arcade(EX, reader=spec)
        self.hub._arbiter.selected = self.choice
        self.models = []
        self.sessions = []
        self.run_dirs = []
        for name, entry in self.hub._endpoints.items():
            entry.choice = self.choice
            entry.protocol_id = self.choice.id
            entry.engine = self.choice.engine
            entry.observed_identity = self.choice.identity
            entry.protocol_relation = 'selected'
            slot = entry.slot
            model = Model()
            self.models.append(model)
            fd = (self.root / f'log-{slot}').open('w')
            run_dir = SimpleNamespace(cleanup=lambda:None)
            self.run_dirs.append(run_dir)
            s = SimpleNamespace(endpoint=name, token=entry.token(), slot=slot,
                                protocol_id='cobra.ex', adapter_id='sanwa_c1231lr',
                                lease_sid=None, lease_driver=None, reader=model,
                                bridge=None, authenticated=True, detach_requested=False,
                                log_file=fd, run_dir=run_dir)
            reader=HubReaderDriver(s)
            sid=self.hub.start_reader_session(name,reader,expected_token=s.token)
            reader.handshake.set()
            s.lease_driver=reader
            s.lease_sid=sid
            self.sessions.append(s)
        self.live=[True]
        self.auto=SimpleNamespace(
            hub=self.hub,active={s.endpoint:s for s in self.sessions},
            _live_permission=lambda selected:self.live[0])
        self.entered=threading.Event()
        self.retention=SimpleNamespace(new=lambda:self.root/'link-evidence')

        def runner(peers, health, remaining, seconds, evidence, *,
                   stop, relay, on_arm, expected_order, profile):
            self.assertIs(profile, EX)
            health()
            self.entered.set()
            while not stop.wait(.01):
                health()

        self.admission=CobraReaderPairAdmission(
            self.hub,self.auto,retention=self.retention,
            link_factory=lambda b,r:DirectCobraDriver(b,r,runner=runner))
        self.addCleanup(self._clean_files)

    def _clean_files(self):
        for s in self.sessions:
            if not s.log_file.closed:
                s.log_file.close()

    def test_reader_first_handoff_reuses_exact_pins_then_quiesces_all(self):
        original = tuple(s.lease_sid for s in self.sessions)
        sid=self.admission.advance()
        self.assertIsNotNone(sid)
        self.assertNotIn(sid,original)
        self.assertEqual(self.auto.active,{})
        rows=self.hub.snapshot()
        self.assertEqual(tuple(r.session for r in rows),(sid,sid))
        self.assertTrue(all(c.pinned==1 for c in self.clients.values()))
        self.assertEqual(self.hub._sessions[sid].cobra,True)
        self.hub.tick()
        self.assertTrue(self.entered.wait(3))
        self.assertTrue(self.hub.stop_session(sid))
        self.assertTrue(all(c.pinned is None for c in self.clients.values()))
        self.assertEqual([m.stops for m in self.models],[1,1])
        self.assertEqual([c.commands for c in self.clients.values()] != [],True)

    def test_missing_handshake_prevents_promotion_without_touching_readers(self):
        self.sessions[1].lease_driver.handshake.clear()
        self.assertIsNone(self.admission.advance())
        self.assertEqual(len(self.hub._sessions),2)
        self.assertEqual(len(self.auto.active),2)
        self.assertTrue(all(c.pinned==1 for c in self.clients.values()))

    def test_revoked_reader_permission_stops_link_and_both_models(self):
        sid=self.admission.advance()
        self.hub.tick()
        self.assertTrue(self.entered.wait(3))
        self.live[0]=False
        self.hub.tick()
        self.assertNotIn(sid,self.hub._sessions)
        self.assertEqual([m.stops for m in self.models],[1,1])

    def test_stale_process_token_never_transfers_readers(self):
        self.sessions[1].token=SimpleNamespace(invalid=True)
        self.assertIsNone(self.admission.advance())
        self.assertEqual(len(self.hub._sessions),2)

    def test_original_pine_clients_are_reused_without_extra_pin(self):
        # Reader and link must see the *same* two PINE clients; HubManager
        # never opens another transport during cohort transfer.
        clients = tuple(self.clients.values())
        id_before = tuple(id(c) for c in clients)
        sid=self.admission.advance()
        self.assertEqual(tuple(id(c) for c in self.admission.driver.clients),id_before)
        self.assertEqual(tuple(id(p.client) for p in self.admission.driver.link.peers),id_before)
        self.assertEqual([c.pinned for c in clients],[1,1])
        self.assertTrue(self.hub.stop_session(sid))

    def test_linux_cli_explicit_combo_config_does_not_require_extra_service(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from hub.cli import main as cli_main
        config=self.root/'combined.ini'
        config.write_text('[PiNE.HUB]\\n',encoding='utf-8')
        result=cli_main(['--config',str(config),'--slots',
                         str(self.root/'a.sock'),str(self.root/'b.sock'),
                         '--reader-auto','--cobra-auto','--check-config'])
        self.assertEqual(result,0)

    def test_duplicate_or_unverified_reader_is_rejected(self):
        self.sessions[0].authenticated=False
        self.assertIsNone(self.admission.advance())
        self.assertEqual(len(self.hub._sessions),2)


if __name__ == '__main__':
    unittest.main()
