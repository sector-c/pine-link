import contextlib
import io
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from arcade_profiles import EX, JP
from adapters.cobra.auto import connect_pair, eligible, EvidenceRetention, observed_generations
from pine_config import parse_args
from pine_link import main, supervise
from platforms.base import Capabilities
from tests.test_arcade_discovery import Client


PROTOCOLS = Path(__file__).resolve().parents[1] / 'protocols'


class AutoTests(unittest.TestCase):
    def setUp(self):
        self.stop = threading.Event()
        self.generations = ('generation-a', 'generation-b')
        self.backend = SimpleNamespace(capabilities=Capabilities(
            unix_discovery=True, process_identity=True, peer_identity=True,
            private_file_permissions=True))
        self.a = Client('/a', role=1, status=0)
        self.b = Client('/b', role=0, status=0)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def config(self, *args):
        return parse_args(args, default_config=self.root/'test.ini')

    def test_opt_in_and_override(self):
        self.assertFalse(self.config().cobra_auto)
        self.assertTrue(self.config('--cobra-auto').cobra_auto)
        (self.root/'test.ini').write_text('[PiNE.LINK]\ncobra_auto=yes\n')
        self.assertTrue(self.config().cobra_auto)
        self.assertFalse(self.config('--cobra-observe-only').cobra_auto)

    def route(self, a=None, b=None, *, enabled=True, supported=True, result=0):
        a, b = a or self.a, b or self.b
        with patch('adapters.cobra.auto.eligible', return_value=supported), \
             patch('adapters.cobra.auto.observed_generations', return_value=self.generations), \
             patch('adapters.cobra.auto.connect_pair', return_value=result) as connect, \
             patch.object(self.stop, 'wait', side_effect=lambda _: self.stop.set()), \
             contextlib.redirect_stdout(io.StringIO()):
            status = supervise(a,b,self.stop,time.monotonic()+1,.001,PROTOCOLS,cobra_auto=enabled)
        return status, connect

    def test_ex_routes_once_including_reversed_endpoints(self):
        status, connect = self.route()
        self.assertEqual(status,0)
        connect.assert_called_once()
        self.assertEqual(connect.call_args.args[:2],(self.a,self.b))

    def test_failed_session_waits_no_retry(self):
        status, connect = self.route(result=1)
        self.assertEqual(status,1)
        connect.assert_called_once()

    def test_disabled_still_observes(self):
        status, connect = self.route(enabled=False)
        self.assertEqual(status,0)
        connect.assert_not_called()

    def test_unsupported_transport_still_observes(self):
        status, connect = self.route(supported=False)
        self.assertEqual(status,0)
        connect.assert_not_called()

    def test_jp_routes_matching_pair(self):
        status, connect = self.route(Client('/a',JP), Client('/b',JP,1))
        self.assertEqual(status,0)
        connect.assert_called_once()
        self.assertIs(connect.call_args.kwargs['profile'], JP)

    def test_mixed_duplicate_roles_and_missing_stay_read_only(self):
        for a,b in ((self.a,Client('/b',JP)),
                    (self.a,Client('/b',role=1)),
                    (self.a,Client('/a',role=0)),
                    (self.a,Client('/b',identity=('', '', '')))):
            self.stop.clear()
            _, connect = self.route(a,b)
            connect.assert_not_called()

    def test_transport_eligibility(self):
        self.assertTrue(eligible(self.a,self.b,backend=self.backend))
        self.assertFalse(eligible(Client('28011'),self.b,backend=self.backend))
        self.assertFalse(eligible(self.a,self.b,backend=SimpleNamespace(capabilities=Capabilities())))

    def test_handoff_closes_discovery_and_uses_budgeted_policy(self):
        def direct(endpoints,timeout,seconds,evidence,*,backend,stop,relay,expected_generations,profile):
            self.assertTrue(self.a.closed and self.b.closed)
            self.assertEqual(endpoints,('/a','/b'))
            self.assertIsNone(seconds)
            self.assertEqual(expected_generations,self.generations)
            self.assertTrue(1<=timeout<=130)
            self.assertEqual(evidence.parent.stat().st_mode & 0o777,0o700)
            self.assertEqual(relay.keywords,{'phase89_policy':'budgeted','bounded_trace':True})
            self.assertFalse(stop.is_set())
            self.stop.set()
            self.assertTrue(stop.is_set())
            return 130
        root=self.root/'private';root.mkdir(mode=0o700)
        with patch('adapters.cobra.auto.tempfile.mkdtemp',return_value=str(root)), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(connect_pair(self.a,self.b,self.stop,float('inf'),backend=self.backend,session_factory=direct,generations=self.generations,retention=EvidenceRetention()),0)

    def test_jp_handoff_uses_no_ex_phase89_policy(self):
        direct=Mock(return_value=0)
        root=self.root/'private';root.mkdir(mode=0o700)
        with patch('adapters.cobra.auto.tempfile.mkdtemp',return_value=str(root)), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(connect_pair(self.a,self.b,self.stop,float('inf'),backend=self.backend,
                             session_factory=direct,generations=self.generations,retention=EvidenceRetention(),profile=JP),0)
        self.assertIs(direct.call_args.kwargs['profile'], JP)
        self.assertEqual(direct.call_args.kwargs['relay'].keywords,{'phase89_policy':None,'bounded_trace':True})

    def test_expired_deadline_never_connects(self):
        direct=Mock()
        self.assertEqual(connect_pair(self.a,self.b,self.stop,time.monotonic()-1,backend=self.backend,session_factory=direct,generations=self.generations,retention=EvidenceRetention()),0)
        direct.assert_not_called()

    def test_waits_for_both_new_generations_and_reconnects(self):
        old=self.generations
        partial=('new-a',old[1]);fresh=('new-a','new-b')
        observations=iter([old,old,None,partial,old[::-1],fresh,fresh])
        def connect(*args,**kwargs):
            if kwargs['generations']==fresh:
                self.stop.set()
                return 0
            return 1
        with patch('adapters.cobra.auto.eligible',return_value=True), \
             patch('adapters.cobra.auto.observed_generations',side_effect=lambda *a:next(observations)), \
             patch('adapters.cobra.auto.connect_pair',side_effect=connect) as handoff, \
             contextlib.redirect_stdout(io.StringIO()):
            status=supervise(self.a,self.b,self.stop,time.monotonic()+2,.001,PROTOCOLS,cobra_auto=True)
        self.assertEqual(status,1)  # earlier fault remains visible on eventual exit
        self.assertEqual([c.kwargs['generations'] for c in handoff.call_args_list],[old,fresh])

    def test_unverified_generation_never_hands_off(self):
        with patch('adapters.cobra.auto.eligible',return_value=True), \
             patch('adapters.cobra.auto.observed_generations',return_value=None), \
             patch('adapters.cobra.auto.connect_pair') as connect, \
             patch.object(self.stop,'wait',side_effect=lambda _:self.stop.set()), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(supervise(self.a,self.b,self.stop,time.monotonic()+1,.001,PROTOCOLS,cobra_auto=True),0)
        connect.assert_not_called()

    def test_observed_generations_reads_distinct_verified_peers(self):
        from tests.test_cobra_direct import Backend, Client as DirectClient
        backend=Backend()
        a,b=DirectClient('/a',backend),DirectClient('/b',backend)
        self.assertEqual(observed_generations(a,b,backend=backend),tuple(backend.ids.values()))
        self.assertFalse(a.pinned or b.pinned or a.calls or b.calls)
        b.pid=a.pid
        self.assertIsNone(observed_generations(a,b,backend=backend))
        b.pid=12
        del backend.ids[12]
        self.assertIsNone(observed_generations(a,b,backend=backend))

    def test_retention_prunes_only_own_oldest(self):
        unrelated=self.root/'unrelated';unrelated.mkdir()
        retention=EvidenceRetention()
        original=tempfile.mkdtemp
        with patch('adapters.cobra.auto.tempfile.mkdtemp',side_effect=lambda **kw:original(dir=self.root,**kw)):
            paths=[retention.new().parent for _ in range(5)]
        self.assertFalse(paths[0].exists() or paths[1].exists())
        self.assertTrue(all(p.exists() for p in paths[2:]))
        self.assertTrue(unrelated.exists())

    def test_cli_propagates_opt_in(self):
        with patch('pine_link.Pine',side_effect=[self.a,self.b]), patch('pine_link.supervise',return_value=0) as supervisor:
            self.assertEqual(main(['/a','/b','--cobra-auto']),0)
        self.assertTrue(supervisor.call_args.kwargs['cobra_auto'])


if __name__ == '__main__':
    unittest.main()
