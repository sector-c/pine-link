import contextlib
import io
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from arcade_profiles import EX, JP
from pine_link import main, select_protocol, supervise, ENGINES
from protocol_registry import scan
from tests.test_arcade_discovery import Client, META

PROTOCOLS = Path(__file__).resolve().parents[1] / 'protocols'


class SupervisorTests(unittest.TestCase):
    def run_one(self, a, b, engines):
        stop=threading.Event()
        output=io.StringIO()
        with patch.dict('pine_link.ENGINES',engines), patch.object(stop,'wait',side_effect=lambda _:stop.set()), contextlib.redirect_stdout(output):
            supervise(a,b,stop,time.monotonic()+1,.005,PROTOCOLS)
        return output.getvalue()

    def test_retail_profiles_unchanged(self):
        r=scan(PROTOCOLS)
        self.assertEqual(len(r.entries),10);self.assertFalse(r.issues)
        for identity,p in r.entries.items():
            selected,_=select_protocol((identity,0),(identity,0),r)
            if p.engine == 'gt3-pine-relay-v1':
                self.assertIs(selected,p)
                continue
            if p.engine == 'system2x6-observe-v1':
                self.assertIs(selected,p)
                continue
            if p.engine in ('system246-ilsock-relay-v1', 'system246-tc3-ring-relay-v1',
                             'system256-t5dr-live-relay-v1'):
                self.assertIsNone(selected)  # explicit --rrv-link only
                continue
            self.assertIs(selected,p)
            self.assertEqual(p.engine,'ee-ss2-ring-relay-v1' if p.id=='ss2.u' else 'ee-ring-relay-v1')

    def test_retail_supervisor_routes_existing_engine(self):
        identity=('slus-20645','7290669c','1.00')
        a,b=Client('a',identity=identity,status=0),Client('b',identity=identity,status=0)
        ring,arcade=Mock(),Mock();ring.return_value.ready.return_value=True
        out=self.run_one(a,b,{'ee-ring-relay-v1':ring,'system2x6-observe-v1':arcade})
        ring.return_value.run.assert_called_once();arcade.assert_not_called()
        self.assertIn('Selected protocol: namco.tc3.usa.1.00',out)
        self.assertEqual(a.reads+b.reads,[])

    def test_arcade_supervisor_routes_observer_only(self):
        a,b=Client('a',role=1),Client('b')
        ring,arcade=Mock(),Mock(wraps=ENGINES['system2x6-observe-v1'])
        out=self.run_one(a,b,{'ee-ring-relay-v1':ring,'system2x6-observe-v1':arcade})
        arcade.assert_called_once_with(EX);ring.assert_not_called()
        self.assertIn('Selected arcade profile: cobra.ex',out)
        self.assertIn('PCB 1: b PCB 2: a',out)
        self.assertIn('ARCADE OBSERVATION ACTIVE',out)

    def test_jp_supervisor_selects_read_only(self):
        a,b=Client('a',JP),Client('b',JP,1)
        ring,arcade=Mock(),Mock(wraps=ENGINES['system2x6-observe-v1'])
        out=self.run_one(a,b,{'ee-ring-relay-v1':ring,'system2x6-observe-v1':arcade})
        arcade.assert_called_once_with(JP);ring.assert_not_called()
        self.assertIn('experimental relay:',out.lower())
        self.assertIn('unqualified',out)

    def test_mixed_revision_never_dispatches(self):
        ring,arcade=Mock(),Mock()
        out=self.run_one(Client('a'),Client('b',JP,1),{'ee-ring-relay-v1':ring,'system2x6-observe-v1':arcade})
        ring.assert_not_called();arcade.assert_not_called()
        self.assertIn('revision mismatch: cobra.ex vs cobra.jp',out)

    def test_arcade_never_falls_back_to_retail_registry(self):
        r=SimpleNamespace(entries={META:object()})
        self.assertIsNone(select_protocol((META,0),(META,0),r)[0])

    def test_list_profiles_no_pine(self):
        with patch('pine_link.Pine') as pine, contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(['--list-protocols','--protocol-dir',str(PROTOCOLS)]),0)
            pine.assert_not_called()
        self.assertIn('10 valid protocol(s)',out.getvalue())
        self.assertIn('gt3.u.110.protocol',out.getvalue())
        self.assertIn('ss2.u.protocol',out.getvalue())
        self.assertIn('ARCADE (read-only): cobra.ex',out.getvalue())
        self.assertIn('ARCADE (read-only): cobra.jp',out.getvalue())


if __name__=='__main__': unittest.main()
