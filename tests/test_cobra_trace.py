import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from arcade_profiles import EX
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
