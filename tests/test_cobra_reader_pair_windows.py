"""Synthetic Windows two-reader handoff. Native PCSX2x6 gameplay is NOT exercised."""
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from adapters.cobra.windows_session import WindowsStore
from arcade_profiles import EX, JP
from hub.arbitration import ProtocolChoice
from hub.cobra_direct import DirectCobraDriver
from hub.cobra_reader_pair import CobraReaderPairAdmission
from hub.manager import HubManager
from hub.reader_lease import HubReaderDriver
from platforms.process import ProcessIdentity
from platforms.windows import WindowsBackend
from protocol_registry import load
from reader_permissions import authorized_reader
from tests.test_cobra_reader_pair import Model
from tests.test_cobra_managed import Proc
from tests.test_hub_cobra_admission import Client


class CombinedWindowsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        def create(parent,name):
            p=parent/name;p.mkdir();return p
        self.store=WindowsStore(self.root,create=create,verify=Mock())
        self.backend=WindowsBackend()
        self.procs=[Proc(pid) for pid in (101,102)]
        self.ids={p.pid:ProcessIdentity(p.pid,1,'windows-filetime') for p in self.procs}
        self.backend.process_identity=self.ids.get
        self.watches=[]
        def watch(pid,*,expected):
            w=Mock();w.current.return_value=expected;self.watches.append(w);return w
        self.backend.watch_process=watch
        self.clients={str(28011+i):Client(str(28011+i),p,EX,1-i)
                      for i,p in enumerate(self.procs)}
        for c in self.clients.values():
            c.connection_process_snapshot=lambda c=c: (c.epoch,self.ids[c.process.pid],False) if c.connected else None
        self.hub=None
        self.models=[]
        self.sessions=[]
        self.runner_entered=threading.Event()
        self._prepare_hub(True)

    def _prepare_hub(self, qualified, profile=EX):
        if self.hub is not None:
            self.hub.close()
        for client in self.clients.values():
            client.profile = profile
        self.hub=HubManager(tuple(self.clients),client_factory=self.clients.__getitem__,
                            probe=Client.info,backend=self.backend, registry_provider=lambda:None,
                            slot_ids=(1,2), windows_cobra_qualification=qualified,
                            reader_qualification=True)
        self.addCleanup(self.hub.close)
        self.hub.tick()
        spec=load(Path(__file__).resolve().parents[1]/'protocols'/f'{profile.id}.reader.protocol').reader
        self.choice=ProtocolChoice.from_arcade(profile,reader=spec)
        self.hub._arbiter.selected=self.choice
        spec=authorized_reader(self.choice)
        self.models=[];self.sessions=[]
        for name,e in self.hub._endpoints.items():
            e.choice=self.choice
            e.protocol_id=self.choice.id
            e.engine=self.choice.engine
            e.observed_identity=self.choice.identity
            e.protocol_relation='selected'
            e.match=spec.discovery_match
            model=Model();self.models.append(model)
            logfile=(self.root/f'reader-{e.slot}.log').open('w')
            self.addCleanup(logfile.close)
            s=SimpleNamespace(endpoint=name,token=e.token(),slot=e.slot,
                  protocol_id=profile.id,adapter_id=spec.adapter,
                  lease_sid=None,lease_driver=None, reader=model,
                  authenticated=True,detach_requested=False,log_file=logfile,
                  run_dir=SimpleNamespace(cleanup=lambda:None))
            driver=HubReaderDriver(s,windows=True)
            sid=self.hub.start_reader_session(name,driver,expected_token=s.token)
            driver.handshake.set()
            s.lease_driver=driver;s.lease_sid=sid
            self.sessions.append(s)
        self.auto=SimpleNamespace(hub=self.hub,active={s.endpoint:s for s in self.sessions},
                                  _live_permission=lambda selected:True)
        self.admission=CobraReaderPairAdmission(self.hub,self.auto,windows_store=self.store,
                      link_factory=lambda b,r,**kw:DirectCobraDriver(b,r,runner=self.runner,**kw))

    def runner(self,peers,health,remaining,seconds,evidence,*,stop,relay,on_arm,expected_order,claim,profile):
        self.assertEqual(profile.id, self.choice.id)
        self.assertIsNone(seconds)
        self.assertEqual(claim,self.store.claim)
        health();self.runner_entered.set()
        while not stop.wait(.01):health()

    def test_handoff_windows_uses_same_pinned_sockets_and_orderly_cleanup(self):
        clients=tuple(self.clients.values());old_sid=[s.lease_sid for s in self.sessions]
        sid=self.admission.advance()
        self.assertIsNotNone(sid)
        self.assertNotIn(sid,old_sid)
        self.assertEqual(self.auto.active,{})
        self.assertEqual([c.pinned for c in clients],[1,1])
        self.assertEqual(tuple(id(p.client) for p in self.admission.driver.link.peers),
                         tuple(id(c) for c in clients))
        self.hub.tick();self.assertTrue(self.runner_entered.wait(2))
        self.assertTrue(self.hub.stop_session(sid))
        self.assertTrue(all(c.pinned is None for c in clients))
        self.assertEqual([m.stops for m in self.models],[1,1])
        for watch in self.watches:watch.close.assert_called_once_with()

    def test_windows_without_explicit_cohort_permission_cannot_transfer(self):
        # Separate single-reader leases work, but joint relay remains rejected.
        self.hub._windows_cobra_qualification=False
        self.assertIsNone(self.admission.advance())
        self.assertEqual(len(self.hub._sessions),2)
        self.assertFalse(self.watches)

    def test_second_reader_still_starting_is_pending_not_a_fatal_error(self):
        # ReaderAuto.active gains a session before the model connects and its
        # HubReaderDriver is installed. A freshly discovered second cabinet
        # must not crash Cobra admission or disturb the first reader lease.
        second=self.sessions[1]
        driver,sid=second.lease_driver,second.lease_sid
        second.lease_driver=None
        second.lease_sid=None
        try:
            self.assertIsNone(self.admission.advance())
            self.assertEqual(len(self.hub._sessions),2)
            self.assertEqual(len(self.auto.active),2)
            self.assertFalse(self.watches)
            self.assertEqual([c.pinned for c in self.clients.values()],[1,1])
        finally:
            second.lease_driver,second.lease_sid=driver,sid
        # Once the reader finishes, the same hub connections may be promoted.
        cohort=self.admission.advance()
        self.assertIsNotNone(cohort)
        self.assertEqual([c.pinned for c in self.clients.values()],[1,1])
        self.assertTrue(self.hub.stop_session(cohort))

    def test_missing_or_unqualified_reader_cannot_be_admitted(self):
        second=self.sessions[1]
        self.auto.active.pop(second.endpoint)
        self.assertIsNone(self.admission.advance())
        self.auto.active[second.endpoint]=second
        original=second.lease_driver
        second.lease_driver=object()
        try:
            self.assertIsNone(self.admission.advance())
            self.assertEqual(len(self.hub._sessions),2)
            self.assertFalse(self.watches)
        finally:
            second.lease_driver=original

    def test_unverified_reader_handshake_blocks_handoff(self):
        self.sessions[0].lease_driver.handshake.clear()
        self.assertIsNone(self.admission.advance())
        self.assertEqual(len(self.hub._sessions),2)

    def test_watch_failure_preserves_reader_leases_without_extra_pine_clients(self):
        def watch(pid, *, expected):
            if pid == 102:
                return None
            w=Mock();w.current.return_value=expected;self.watches.append(w);return w
        self.backend.watch_process=watch
        self.assertIsNone(self.admission.advance())
        self.assertEqual(len(self.hub._sessions),2)
        self.assertEqual(len(self.auto.active),2)
        self.assertEqual([c.pinned for c in self.clients.values()],[1,1])
        for w in self.watches:w.close.assert_called_once_with()

    def test_stale_process_generation_prevents_promotion(self):
        self.sessions[1].token=SimpleNamespace(invalid=True)
        self.assertIsNone(self.admission.advance())
        self.assertEqual(len(self.hub._sessions),2)
        self.assertEqual(len(self.auto.active),2)

    def test_matching_jp_readers_promote_on_windows(self):
        self._prepare_hub(True, JP)
        sid = self.admission.advance()
        self.assertIsNotNone(sid)
        self.hub.tick()
        self.assertTrue(self.runner_entered.wait(2))
        self.assertTrue(self.hub.stop_session(sid))

    def test_jp_selection_does_not_promote_ex_readers(self):
        self.choice=ProtocolChoice.from_arcade(JP,reader=load(
            Path(__file__).resolve().parents[1]/'protocols/cobra.jp.reader.protocol').reader)
        self.hub._arbiter.selected=self.choice
        self.assertIsNone(self.admission.advance())
        self.assertEqual(len(self.hub._sessions),2)

    def test_cli_requires_explicit_windows_optin_and_exact_two_ports(self):
        from hub import cli
        with patch.object(cli.sys,'platform','win32'):
            args=['--cobra-windows-qualification','--reader-auto','--confirm-disposable',
                  '--seconds','180','--slots','28011','28012','--check-config']
            self.assertEqual(cli.main(args),0)
            for bad in (['--cobra-windows-qualification','--reader-auto','--slots','28011','28012',
                         '--seconds','180','--check-config'],
                        args[:]+['--reader-exe','reader.exe']):
                with self.subTest(bad=bad),self.assertRaises(SystemExit):cli.main(bad)

    def test_normal_windows_startup_is_link_only_with_eight_slots(self):
        # PCSX2x6 v0.3.0+ has a built-in Cobra reader: no PiNE.READER by default.
        from hub import cli
        with (patch.object(cli.sys, 'platform', 'win32'),
              patch.dict(cli.os.environ, {'LOCALAPPDATA': str(self.root)}),
              patch.object(cli, 'HubManager') as manager,
              patch.object(cli, 'ShutdownController'),
              patch('hub.legacy_auto.RetailPairAdmission'),
              patch('adapters.cobra.windows_session.WindowsStore') as store,
              patch('hub.cobra_direct.DirectCobraAdmission') as direct,
              patch('hub.reader_auto.ReaderAuto') as reader,
              patch('hub.cobra_reader_pair.CobraReaderPairAdmission') as combined):
            hub = manager.return_value
            hub.snapshot.return_value = ()
            hub.run.return_value = 0
            self.assertEqual(cli.main(['--windows-normal', '--slot', '28011']), 0)
            self.assertEqual(manager.call_args.args[0], tuple(map(str, range(28011, 28019))))
            self.assertTrue(manager.call_args.kwargs['windows_cobra_qualification'])
            self.assertFalse(manager.call_args.kwargs['reader_qualification'])
            reader.assert_not_called()
            combined.assert_not_called()
            direct.assert_called_once_with(hub, windows_store=store.return_value)
            hub.run.assert_called_once()

    def test_normal_windows_startup_legacy_readers_with_reader_auto(self):
        from hub import cli
        with (patch.object(cli.sys, 'platform', 'win32'),
              patch.dict(cli.os.environ, {'LOCALAPPDATA': str(self.root)}),
              patch.object(cli, 'HubManager') as manager,
              patch.object(cli, 'ShutdownController'),
              patch('hub.legacy_auto.RetailPairAdmission'),
              patch('adapters.cobra.windows_session.WindowsStore') as store,
              patch('hub.reader_auto.ReaderAuto') as reader,
              patch('hub.cobra_reader_pair.CobraReaderPairAdmission') as combined):
            hub = manager.return_value
            hub.snapshot.return_value = ()
            hub.run.return_value = 0
            self.assertEqual(cli.main(['--windows-normal', '--reader-auto', '--slot', '28011']), 0)
            self.assertEqual(manager.call_args.args[0], tuple(map(str, range(28011, 28019))))
            self.assertTrue(manager.call_args.kwargs['windows_cobra_qualification'])
            self.assertTrue(manager.call_args.kwargs['reader_qualification'])
            self.assertTrue(reader.call_args.kwargs['print_capture'])
            self.assertTrue(reader.call_args.kwargs['trace_cards'])
            combined.assert_called_once_with(hub, reader.return_value, windows_store=store.return_value)
            hub.run.assert_called_once()

    def test_normal_windows_mode_rejects_conflicting_modes(self):
        from hub import cli
        with patch.object(cli.sys, 'platform', 'win32'):
            for flags in (['--cobra-auto'], ['--cobra-windows-qualification'],
                          ['--reader-exe', 'reader.exe']):
                with self.subTest(flags=flags), self.assertRaises(SystemExit):
                    cli.main(['--windows-normal', '--check-config', *flags])
        with patch.object(cli.sys, 'platform', 'linux'), self.assertRaises(SystemExit):
            cli.main(['--windows-normal', '--check-config'])

if __name__=='__main__':unittest.main()
