"""Windows direct hub qualification policy, with synthetic process evidence."""
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from arcade_profiles import EX, JP
from adapters.cobra.windows_session import WindowsStore
from hub.cobra_direct import DirectCobraAdmission, DirectCobraDriver, supported
from hub.manager import HubManager
from platforms.process import ProcessIdentity
from platforms.windows import WindowsBackend
from tests.test_hub_cobra_admission import Client
from tests.test_cobra_managed import Proc


class WindowsHubTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve()
        def create(parent,name):
            p=parent/name;p.mkdir();return p
        self.store=WindowsStore(self.root,create=create,verify=Mock())
        self.backend=WindowsBackend()
        self.procs=[Proc(i) for i in (101,102,103)]
        self.ids={p.pid:ProcessIdentity(p.pid,1,'windows-filetime') for p in self.procs}
        self.watches=[];self.runs=[];self.entered=threading.Event()
        self.backend.watch_process=self.watch
        self.clients={str(28011+i):Client(str(28011+i),p,EX if i<2 else JP,1-i if i<2 else 0)
                      for i,p in enumerate(self.procs)}
        for c in self.clients.values():
            c.connection_process_snapshot=lambda c=c: (c.epoch,self.ids[c.process.pid],False) if c.connected else None
        self.a,self.b,self.extra=self.clients.values()
        self.hub=self.new_hub(True)
        self.admission=DirectCobraAdmission(self.hub,windows_store=self.store,
                     driver_factory=lambda b,r,**kw:DirectCobraDriver(b,r,runner=self.runner,**kw))

    def new_hub(self, enabled):
        h=HubManager(tuple(self.clients),client_factory=self.clients.__getitem__,probe=Client.info,
                     backend=self.backend,registry_provider=lambda:None,slot_ids=(2,7,8),
                     windows_cobra_qualification=enabled)
        self.addCleanup(h.close);return h

    def watch(self,pid,*,expected):
        w=Mock();w.current.return_value=expected;self.watches.append(w);return w

    def runner(self,peers,health,remaining,seconds,evidence,*,stop,relay,on_arm,expected_order,claim,profile):
        self.assertIs(profile, self.a.profile)
        self.runs.append((peers,expected_order,seconds,evidence))
        health();self.assertEqual(claim,self.store.claim);self.entered.set()
        while not stop.wait(.01):health()

    def start(self):
        self.hub.tick();sid=self.admission.advance();self.assertIsNotNone(sid)
        self.hub.tick();self.assertTrue(self.entered.wait(2));return sid

    def test_default_windows_stays_observation_only(self):
        self.assertFalse(supported(self.backend))
        self.hub.tick();self.assertIsNone(DirectCobraAdmission(self.hub).advance())
        self.assertFalse(self.watches or self.runs)
        with self.assertRaisesRegex(RuntimeError,'observation-only'):
            self.hub.start_session(tuple(self.clients)[:2],DirectCobraDriver(self.backend,None,windows_store=self.store))

    def test_store_alone_does_not_enable_qualification(self):
        h=self.new_hub(False);h.tick()
        self.assertIsNone(DirectCobraAdmission(h,windows_store=self.store).advance())
        self.assertFalse(self.watches or self.runs)

    def test_explicit_hub_reuses_pinned_connections_and_releases_watches(self):
        sid=self.start();self.assertEqual(self.runs[0][1:3],((1,0),None))
        self.assertEqual([r.session for r in self.hub.snapshot()],[sid,sid,0])
        self.assertTrue(self.hub.stop_session(sid));self.assertFalse(self.admission.driver.unquiesced)
        self.assertTrue((self.runs[0][3]/'peer-timing.json').is_file())
        self.assertIsNone(self.a.pinned);self.assertIsNone(self.b.pinned)
        for w in self.watches:w.close.assert_called_once_with()
        self.assertTrue(all(p.poll() is None for p in self.procs))
        self.assertFalse(self.a.commands or self.b.commands)

    def test_duplicate_roles_and_failed_watch_release_all_pins(self):
        self.a.role=0;self.hub.tick();self.assertIsNone(self.admission.advance())
        self.assertFalse(self.runs);self.assertIsNone(self.a.pinned);self.assertIsNone(self.b.pinned)
        for w in self.watches:w.close.assert_called_once_with()
        self.a.role=1;self.backend.watch_process=lambda pid,expected:None if pid==102 else self.watch(pid,expected=expected)
        self.hub.tick();self.assertIsNone(self.admission.advance())
        self.assertFalse(self.runs);self.assertIsNone(self.a.pinned);self.assertIsNone(self.b.pinned)
        for w in self.watches:w.close.assert_called_once_with()

    def test_fresh_pair_after_stop_not_single_survivor(self):
        sid=self.start();self.hub.stop_session(sid)
        self.hub.tick();self.assertIsNone(self.admission.advance())
        self.ids[101]=ProcessIdentity(101,2,'windows-filetime')
        self.hub.tick();self.assertIsNone(self.admission.advance())
        self.ids[102]=ProcessIdentity(102,2,'windows-filetime')
        self.hub.tick();self.assertIsNotNone(self.admission.advance())

    def test_matching_jp_pair_runs_with_jp_profile(self):
        self.a.profile = self.b.profile = JP
        self.extra.profile = EX
        sid = self.start()
        self.assertTrue(self.hub.stop_session(sid))

    def test_extra_matching_node_not_admitted(self):
        self.extra.profile=EX;self.hub.tick();self.assertIsNone(self.admission.advance())
        self.assertFalse(self.runs or self.watches)
        self.a.profile=self.b.profile=self.extra.profile=JP
        self.hub.reset_protocol();self.hub.tick();self.assertIsNone(self.admission.advance())
        self.assertFalse(self.runs or self.watches)


if __name__=='__main__':unittest.main()
