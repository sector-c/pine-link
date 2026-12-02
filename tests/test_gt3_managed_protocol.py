import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from protocol_registry import load, scan
from pine_link import main, select_protocol

PROFILE = Path(__file__).resolve().parents[1] / 'protocols' / 'gt3.u.110.protocol'


class ManagedProtocolTests(unittest.TestCase):
    def test_catalogue_and_no_automatic_attachment(self):
        p = load(PROFILE)
        self.assertEqual(p.identity, ('pbpx-95503','8aa991b0','1.10'))
        self.assertEqual(p.engine, 'gt3-managed-v1')
        self.assertEqual(p.nodes, 8)
        r = scan(PROFILE.parent)
        self.assertIn(p.identity, r.entries)
        for status in (0, 1):
            selected, message = select_protocol((p.identity,status), (p.identity,status), r)
            self.assertIsNone(selected)
            self.assertIn('owned PINE-only session', message)

    def test_reject_wrong_revision_or_activation(self):
        raw = json.loads(PROFILE.read_text())
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'test.protocol'
            for change in ({'activation':'automatic'}, {'nodes':1}, {'nodes':9}, {'nodes':True}, {'engine':'ee-ring-relay-v1'},
                           {'revision':dict(raw['revision'],crc='00000000')}, {'write':True}):
                p.write_text(json.dumps(dict(raw, **change)))
                with self.assertRaises(ValueError):
                    load(p)

    def test_normal_gt3_dispatch(self):
        with patch('hub.gt3_cli.main', return_value=0) as run:
            self.assertEqual(main(['--gt3','--help']), 0)
            run.assert_called_once_with(['--help'])

    def test_deprecated_standalone_gt3_managed_not_dispatched(self):
        with patch('hub.gt3_cli.main') as run:
            with self.assertRaises(SystemExit) as exc:
                main(['--gt3-managed'])
            self.assertEqual(exc.exception.code, 2)
            run.assert_not_called()
