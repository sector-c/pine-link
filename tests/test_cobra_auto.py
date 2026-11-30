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
from cobra_auto import connect_pair, eligible
from pine_config import parse_args
from pine_link import main, supervise
from platforms.base import Capabilities
from tests.test_arcade_discovery import Client


PROTOCOLS = Path(__file__).resolve().parents[1] / 'protocols'


class AutoTests(unittest.TestCase):
    def setUp(self):
        self.stop = threading.Event()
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
        with patch('cobra_auto.eligible', return_value=supported), \
             patch('cobra_auto.connect_pair', return_value=result) as connect, \
             patch.object(self.stop, 'wait', side_effect=lambda _: self.stop.set()), \
             contextlib.redirect_stdout(io.StringIO()):
            status = supervise(a,b,self.stop,time.monotonic()+1,.001,PROTOCOLS,cobra_auto=enabled)
        return status, connect

    def test_ex_routes_once_including_reversed_endpoints(self):
        status, connect = self.route()
        self.assertEqual(status,0)
        connect.assert_called_once()
        self.assertEqual(connect.call_args.args[:2],(self.a,self.b))

    def test_failed_session_terminal_no_retry(self):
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

    def test_jp_mixed_duplicate_roles_and_missing_stay_read_only(self):
        for a,b in ((Client('/a',JP),Client('/b',JP,1)),
                    (self.a,Client('/b',JP)),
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
        def direct(endpoints,timeout,seconds,evidence,*,backend,stop,relay):
            self.assertTrue(self.a.closed and self.b.closed)
            self.assertEqual(endpoints,('/a','/b'))
            self.assertEqual(seconds,1800)
            self.assertTrue(1<=timeout<=130)
            self.assertEqual(evidence.parent.stat().st_mode & 0o777,0o700)
            self.assertEqual(relay.keywords,{'phase89_policy':'budgeted'})
            self.assertFalse(stop.is_set())
            self.stop.set()
            self.assertTrue(stop.is_set())
            return 130
        root=self.root/'private';root.mkdir(mode=0o700)
        with patch('cobra_auto.tempfile.mkdtemp',return_value=str(root)), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(connect_pair(self.a,self.b,self.stop,float('inf'),backend=self.backend,session_factory=direct),0)

    def test_expired_deadline_never_connects(self):
        direct=Mock()
        self.assertEqual(connect_pair(self.a,self.b,self.stop,time.monotonic()-1,backend=self.backend,session_factory=direct),0)
        direct.assert_not_called()

    def test_cli_propagates_opt_in(self):
        with patch('pine_link.Pine',side_effect=[self.a,self.b]), patch('pine_link.supervise',return_value=0) as supervisor:
            self.assertEqual(main(['/a','/b','--cobra-auto']),0)
        self.assertTrue(supervisor.call_args.kwargs['cobra_auto'])


if __name__ == '__main__':
    unittest.main()
