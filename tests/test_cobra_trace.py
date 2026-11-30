import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from arcade_profiles import EX, JP
from research.cobra_trace import BoundedTrace
from research.cobra_continuous_ex_jp_candidate import run


class TraceTests(unittest.TestCase):
    def test_rotation_preserves_recent_complete_lines_and_bounds_disk(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'relay.jsonl'
            with BoundedTrace(p,limit=30) as f:
                for i in range(10):f.write(json.dumps({'n':i})+'\n')
            files=[p.with_name(p.name+'.1'),p]
            self.assertTrue(all(x.stat().st_size<=30 for x in files))
            self.assertEqual([json.loads(l)['n'] for x in files for l in x.read_text().splitlines()],[6,7,8,9])

    def test_oversized_record_fails(self):
        with tempfile.TemporaryDirectory() as d, BoundedTrace(Path(d)/'trace',limit=5) as f:
            with self.assertRaises(ValueError):f.write('123456\n')

    def test_unbounded_requires_explicit_bounded_ex_mode(self):
        with self.assertRaises(ValueError):run([],None,None)
        with self.assertRaises(ValueError):run([],None,None,profile=EX,cold=True,phase89_policy='budgeted')

    def test_jp_bounded_diagnostics_do_not_enable_ex_barrier(self):
        with self.assertRaisesRegex(ValueError,'supported cold revision policy'):
            run([],None,None,profile=JP,cold=True,phase89_policy='budgeted',bounded_trace=True)
        with self.assertRaisesRegex(ValueError,'budgeted phase89 policy requires cold EX'):
            run([],None,1,profile=JP,cold=True,phase89_policy='budgeted',bounded_trace=True)
        with patch('research.cobra_continuous_ex_jp_candidate.make_runner',side_effect=RuntimeError('runner sentinel')):
            with self.assertRaisesRegex(RuntimeError,'runner sentinel'):
                run([],None,None,profile=JP,cold=True,bounded_trace=True)

    def test_unbounded_mode_still_runs_after_old_thirty_minute_cap(self):
        from types import SimpleNamespace
        from itertools import count
        ticks=count(0,1901)
        live=SimpleNamespace(rx=0,guard=lambda p,i:'same',stable=lambda *a:False,
                             inspect=lambda *a,**kw:None,
                             state=lambda p:(_ for _ in ()).throw(RuntimeError('native stop sentinel')))
        clients=[SimpleNamespace(read=lambda a:0),SimpleNamespace(read=lambda a:1)]
        live.mirror=0
        with tempfile.TemporaryDirectory() as d, \
             patch('research.cobra_continuous_ex_jp_candidate.make_runner',return_value=live), \
             patch('research.cobra_continuous_ex_jp_candidate.time.monotonic',side_effect=lambda:next(ticks)):
            with self.assertRaisesRegex(RuntimeError,'native stop sentinel'):
                run(clients,Path(d),None,profile=EX,cold=True,phase89_policy='budgeted',bounded_trace=True)
            record=json.loads((Path(d)/'relay.jsonl').read_text())
            self.assertEqual(record['event'],'stop')
            self.assertGreater(record['t'],1800)
