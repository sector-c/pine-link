import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cobra_pair as pair
from cobra_sram import inspect, prepare
from tests.test_cobra_sram import fixture, TABLE


class PairTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.a = self.root / 'a.bin'
        self.b = self.root / 'b.bin'
        self.out = self.root / 'pair'
        self.original = fixture()
        self.a.write_bytes(self.original)
        self.b.write_bytes(self.original)

    def test_duplicate_ids_and_independent_copies(self):
        m = pair.prepare_pair(self.a, self.b, self.out, TABLE, 'jp')
        files = [self.out / item['file'] for item in m['cabinets']]
        self.assertEqual([inspect(p.read_bytes(), TABLE) for p in files], [1, 2])
        self.assertFalse(files[0].samefile(files[1]))
        self.assertEqual(self.a.read_bytes(), self.original)
        self.assertEqual(self.b.read_bytes(), self.original)
        self.assertEqual(json.loads((self.out / 'cabinet-pair.json').read_text()), m)
        self.assertEqual(m['cabinets'][0]['sha256'], pair.digest(self.original))

    def test_reversed_roles_preserved(self):
        self.a.write_bytes(prepare(self.original, TABLE, 2))
        m = pair.prepare_pair(self.a, self.b, self.out, TABLE, 'ex')
        self.assertEqual([r['pcb'] for r in m['cabinets']], [2, 1])
        for original, item in zip((self.a, self.b), m['cabinets']):
            self.assertEqual(original.read_bytes(), (self.out / item['file']).read_bytes())

    def test_same_template_allowed(self):
        m = pair.prepare_pair(self.a, self.a, self.out, TABLE, 'jp')
        self.assertEqual([r['pcb'] for r in m['cabinets']], [1, 2])

    def test_existing_directory_never_overwritten(self):
        self.out.mkdir(); sentinel = self.out / 'keep'; sentinel.write_text('keep')
        with self.assertRaises(FileExistsError):
            pair.prepare_pair(self.a, self.b, self.out, TABLE, 'ex')
        self.assertEqual(list(self.out.iterdir()), [sentinel])

    def test_invalid_source_creates_nothing(self):
        self.b.write_bytes(b'invalid')
        with self.assertRaises(ValueError):
            pair.prepare_pair(self.a, self.b, self.out, TABLE, 'jp')
        self.assertFalse(self.out.exists())

    def test_write_failure_cleans_up(self):
        real = pair.write_owned
        def fail_second(path, data, created):
            real(path, data, created)
            if 'endpoint-2' in path.name:
                raise OSError('injected failure')
        with patch('cobra_pair.write_owned', side_effect=fail_second):
            with self.assertRaises(OSError):
                pair.prepare_pair(self.a, self.b, self.out, TABLE, 'jp')
        self.assertFalse(self.out.exists())
        self.assertEqual(self.a.read_bytes(), self.original)

    def test_collision_does_not_remove_unowned_file(self):
        real = pair.write_owned
        def collide(path, data, created):
            if 'endpoint-2' in path.name:
                path.write_bytes(b'unowned')
            real(path, data, created)
        with patch('cobra_pair.write_owned', side_effect=collide):
            with self.assertRaises(FileExistsError):
                pair.prepare_pair(self.a, self.b, self.out, TABLE, 'jp')
        self.assertEqual([p.read_bytes() for p in self.out.iterdir()], [b'unowned'])

    def test_launcher_dispatch(self):
        from pine_link import main
        with patch('cobra_pair.main', return_value=0) as call:
            self.assertEqual(main(['--cobra-prepare-pair', 'args']), 0)
            call.assert_called_once_with(['args'])
