"""Exercise the real registry/supervisor routing, without guest writes."""
import contextlib
import io
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from engines.ee_ss2_ring_relay import ENGINE, IDENTITY, SS2SessionUncertain
from pine_link import main, select_protocol, supervise
from protocol_registry import scan

PROTOCOLS = Path(__file__).resolve().parents[1] / 'protocols'


class SS2SupervisorTests(unittest.TestCase):
    def setUp(self):
        self.registry = scan(PROTOCOLS)
        self.assertFalse(self.registry.issues)
        self.profile = self.registry.entries[IDENTITY]
        self.a = Mock(endpoint='28011')
        self.b = Mock(endpoint='28012')
        self.a.info.return_value = self.b.info.return_value = (IDENTITY, 0)
        self.stop = threading.Event()
        self.engine = Mock()
        self.engine.return_value.ready.return_value = True

    def test_full_registry(self):
        self.assertEqual(len(self.registry.entries), 10)
        self.assertEqual(sum(p.engine == 'gt3-pine-relay-v1' for p in self.registry.entries.values()), 1)
        self.assertEqual(self.profile.engine, ENGINE)
        self.assertEqual(sum(p.engine == 'ee-ring-relay-v1' for p in self.registry.entries.values()), 3)
        self.assertIs(select_protocol((IDENTITY, 0), (IDENTITY, 0), self.registry)[0], self.profile)

    def test_rejects_mismatched_or_inactive_pair(self):
        for other in (None, (IDENTITY, 1), (('slus-20243', '00000000', '1.00'), 0),
                      (('slus-20645', '7290669c', '1.00'), 0)):
            self.assertIsNone(select_protocol((IDENTITY, 0), other, self.registry)[0])

    def run_supervisor(self):
        with patch.dict('pine_link.ENGINES', {ENGINE: self.engine}), contextlib.redirect_stdout(io.StringIO()) as out:
            rc = supervise(self.a, self.b, self.stop, time.monotonic()+1, .001, PROTOCOLS)
        return rc, out.getvalue()

    def test_selects_ss2_and_stops_normally(self):
        self.engine.return_value.run.side_effect = lambda *_: self.stop.set()
        rc, out = self.run_supervisor()
        self.assertEqual(rc, 0)
        self.engine.assert_called_once_with(self.profile)
        self.engine.return_value.run.assert_called_once()
        self.assertIn('Selected protocol: ss2.u ss2.u.protocol', out)

    def test_uncertain_session_is_not_retried(self):
        self.engine.return_value.run.side_effect = SS2SessionUncertain('test failure')
        rc, out = self.run_supervisor()
        self.assertEqual(rc, 1)
        self.assertTrue(self.stop.is_set())
        self.engine.return_value.run.assert_called_once()
        self.assertIn('SS2 SESSION UNCONFIRMED', out)

    def test_cli_propagates_failure_and_closes_clients(self):
        with patch('pine_link.Pine', side_effect=[self.a, self.b]), patch('pine_link.supervise', return_value=1):
            self.assertEqual(main(['28011', '28012', '--seconds', '1']), 1)
        self.a.close.assert_called_once()
        self.b.close.assert_called_once()

    def test_list_protocols_no_connections(self):
        with patch('pine_link.Pine') as pine, contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(['--list-protocols']), 0)
        pine.assert_not_called()
        self.assertIn('10 valid protocol(s)', out.getvalue())
        self.assertIn('gt3.u.110.protocol', out.getvalue())
        self.assertIn('ss2.u.protocol', out.getvalue())
