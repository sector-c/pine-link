"""Synthetic Windows EX qualification policy and native ACL-only smoke test."""
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from arcade_profiles import EX, ee_address as A
from adapters.cobra.direct_session import RestartRequired
from adapters.cobra.windows_session import WindowsStore, qualify, main
from pine_sol import W
from platforms.process import ProcessIdentity
from platforms.windows import WindowsBackend
from platforms.windows_profile import inspect_dacl
from research.cobra_live_profile import LiveMap
from tests import test_cobra_windows_direct as fixture


def generation(pid, ticks=1):
    return ProcessIdentity(pid, ticks, 'windows-filetime')


class WindowsSessionTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.parent = Path(t.name).resolve()
        self.verify = Mock()
        self.store = self.new_store()
        self.backend = WindowsBackend()
        self.ids = [generation(28011), generation(28012)]
        self.stop = threading.Event()
        self.clients, self.watches, self.runs = [], [], []
        self.backend.watch_process = self.watch
        self.map = LiveMap(EX)

    def new_store(self):
        def create(parent, name):
            p = parent / name; p.mkdir(); return p
        return WindowsStore(self.parent, create=create, verify=self.verify)

    def watch(self, pid, *, expected):
        watch = Mock(); watch.current.return_value = expected
        self.watches.append(watch); return watch

    def factory(self, name, backend):
        c = fixture.Client(name, backend)
        c.identity = self.ids[int(name)-28011]
        c.call = lambda cmd: c.calls.append(cmd) or b''
        self.clients.append(c); return c

    def startup(self, peers, profile):
        self.assertIs(profile, EX)
        outer = self
        class Startup:
            attempted = False
            detected_profile = EX
            order = (1,0)
            clients = peers[::-1]
            def initialize(self, timeout, *, health, before_write):
                health(); before_write(); self.attempted = True
                for i,p in enumerate(self.clients):
                    p.call(W(A(outer.map.mirror),i)+W(A(outer.map.flags),0x61+8*i))
                return {'revision':EX.id}
        return Startup()

    def relay(self, peers, evidence, seconds, *, profile, cold):
        self.runs.append((peers, evidence))
        self.assertTrue(cold); self.assertIs(profile,EX)
        peers[0].call(W(A(self.map.rx+4),1)+W(A(self.map.rx),2))

    def session(self, **kw):
        args=dict(backend=self.backend,stop=self.stop,store=self.store,
                  client_factory=self.factory,startup_factory=self.startup,relay=self.relay)
        args.update(kw)
        return qualify(('28011','28012'),2,1,**args)

    def assert_closed(self):
        self.assertTrue(all(c.closed for c in self.clients))
        for watch in self.watches: watch.close.assert_called_once_with()

    def test_shared_contract_and_private_timing(self):
        self.assertEqual(self.session(),0)
        peers,evidence=self.runs[0]
        self.assertEqual([p.endpoint for p in peers],['28012','28011'])
        self.assertEqual([len(c.calls) for c in self.clients],[1,2])
        self.assertTrue((evidence/'initialization.json').is_file())
        self.assertTrue((evidence/'peer-timing.json').is_file())
        self.assert_closed()

    def test_startup_failure_writes_readiness_report_without_arm(self):
        def factory(peers, profile):
            return SimpleNamespace(
                initialize=Mock(side_effect=RuntimeError('length_not_55')),
                readiness_evidence=lambda: {'last_reason':'length_not_55', 'attempted':False})
        with self.assertRaisesRegex(RuntimeError, 'length_not_55'):
            self.session(startup_factory=factory)
        evidence, = self.store.root.glob('session-*')
        import json
        self.assertEqual(json.loads((evidence/'readiness.json').read_text())['last_reason'], 'length_not_55')
        self.assertTrue((evidence/'peer-timing.json').is_file())
        self.assertFalse(list(self.store.root.glob('arm-*')))
        self.assertFalse(any(c.calls for c in self.clients))

    def test_persistent_interlock_requires_two_fresh_generations(self):
        self.assertEqual(self.session(),0)
        self.store=self.new_store()
        with self.assertRaises(RestartRequired): self.session()
        self.assertFalse(any(c.calls for c in self.clients[-2:]))
        self.ids[0]=generation(28011,2)
        with self.assertRaises(RestartRequired): self.session()
        self.assertFalse(any(c.calls for c in self.clients[-2:]))
        self.ids[1]=generation(28012,2)
        self.assertEqual(self.session(),0)
        self.assert_closed()

    def test_cancel_before_and_during_acquisition(self):
        self.stop.set(); self.assertEqual(self.session(),130)
        self.assertFalse(self.clients or self.watches)
        self.stop.clear()
        def factory(name,backend):
            c=self.factory(name,backend); c.identity=None; self.stop.set(); return c
        self.assertEqual(self.session(client_factory=factory),130)
        self.assert_closed(); self.assertFalse(list(self.store.root.glob('arm-*')))

    def test_uncertain_first_write_retains_markers_and_never_replays(self):
        def factory(name,backend):
            c=self.factory(name,backend)
            if name=='28012':
                def call(cmd): c.calls.append(cmd); raise EOFError('lost reply')
                c.call=call
            return c
        with self.assertRaises(EOFError): self.session(client_factory=factory)
        self.assertEqual([len(c.calls) for c in self.clients],[0,1])
        self.assertEqual(len(list(self.store.root.glob('arm-*'))),2)
        with self.assertRaises(RestartRequired): self.session()
        self.assertFalse(any(c.calls for c in self.clients[-2:]))
        self.assert_closed()

    def test_cancel_during_relay_prevents_more_writes(self):
        def relay(peers,*args,**kw):
            self.stop.set(); peers[0].call(W(A(self.map.rx+4),1)+W(A(self.map.rx),2))
        self.assertEqual(self.session(relay=relay),130)
        self.assertEqual([len(c.calls) for c in self.clients],[1,1]); self.assert_closed()

    def test_store_acl_failure_prevents_any_write(self):
        self.verify.side_effect=ValueError('untrusted ACL')
        with self.assertRaisesRegex(ValueError,'untrusted ACL'): self.session()
        self.assertFalse(any(c.calls for c in self.clients)); self.assert_closed()

    def test_existing_marker_or_invalid_identity_never_adopted(self):
        peers=[SimpleNamespace(identity=i) for i in self.ids]
        self.store.claim(peers)
        with self.assertRaises(RestartRequired): self.store.claim(peers,reserve=False)
        with self.assertRaises(ValueError): self.store.claim([peers[0],peers[0]])
        with self.assertRaises(ValueError): self.store.claim([peers[0],SimpleNamespace(identity=ProcessIdentity(99,1,'linux'))])

    def test_existing_root_must_be_verified(self):
        self.verify.side_effect=ValueError('untrusted ACL')
        with self.assertRaisesRegex(ValueError,'untrusted ACL'): self.new_store()

    @unittest.skipIf(sys.platform=='win32','native Windows CLI would start qualification')
    def test_non_windows_cli_refuses(self):
        self.assertEqual(main(['28011','28012','--confirm-disposable']),2)


@unittest.skipUnless(sys.platform=='win32','requires native Windows ACL APIs')
class NativeStorageTests(unittest.TestCase):
    def test_native_private_root_evidence_and_persistent_markers(self):
        with tempfile.TemporaryDirectory() as directory:
            parent=Path(directory).resolve()
            store=WindowsStore(parent)
            peers=[SimpleNamespace(identity=generation(101)),SimpleNamespace(identity=generation(102))]
            store.claim(peers)
            with self.assertRaises(RestartRequired): WindowsStore(parent).claim(peers)
            evidence=store.new_evidence()
            protected,entries=inspect_dacl(evidence)
            self.assertTrue(protected); self.assertEqual(len(entries),2)
            for marker in store.root.glob('arm-*'):
                _,aces=inspect_dacl(marker)
                self.assertEqual({e[0] for e in aces},{e[0] for e in entries})


if __name__=='__main__': unittest.main()
