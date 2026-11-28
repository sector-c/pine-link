import sys
import tempfile
from pathlib import Path
import unittest

from platforms.windows_profile import (child_path, _descriptor_text, create_private_directory,
                                       inspect_dacl, _native, _user_sid)


class ProfileContractTests(unittest.TestCase):
    def test_names_and_parent(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory).resolve()
            self.assertEqual(child_path(parent, 'cabinet-1'), parent/'cabinet-1')
            for name in ('', '.', '..', 'a/b', 'a\\b', 'C:foo', 'a.', 'NUL', 'com1', 'a b'):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    child_path(parent, name)
            with self.assertRaises(ValueError):
                child_path(Path('relative'), 'ok')
            file = parent/'file'; file.touch()
            with self.assertRaises(ValueError):
                child_path(file, 'ok')

    def test_no_broad_inherited_aces(self):
        self.assertEqual(_descriptor_text('S-1-5-21-123'),
                         'O:S-1-5-21-123D:P(A;OICI;FA;;;S-1-5-21-123)(A;OICI;FA;;;SY)')
        with self.assertRaises(ValueError):
            _descriptor_text('S-1-5-21-123)(A;;FA;;;WD)')

    @unittest.skipIf(sys.platform == 'win32', 'symlink privileges vary on Windows')
    def test_reject_symlink_parent(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory).resolve()
            real = parent/'real'; real.mkdir()
            alias = parent/'alias'; alias.symlink_to(real, target_is_directory=True)
            with self.assertRaises(ValueError):
                child_path(alias, 'ok')


@unittest.skipUnless(sys.platform == 'win32', 'requires native Windows')
class NativeProfileTests(unittest.TestCase):
    def test_fresh_directory_and_refuse_existing(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory).resolve()
            profile = create_private_directory(parent, 'cabinet-1')
            self.assertTrue(profile.is_dir())
            sid = _user_sid(*_native())
            protected, entries = inspect_dacl(profile)
            self.assertTrue(protected)
            self.assertEqual({e[0] for e in entries}, {sid, 'S-1-5-18'})
            self.assertTrue(all(mask == 0x1f01ff and flags & 3 == 3 for _, mask, flags in entries))
            (profile/'marker').write_text('owned')
            _, inherited = inspect_dacl(profile/'marker')
            self.assertEqual({e[0] for e in inherited}, {sid, 'S-1-5-18'})
            with self.assertRaises(OSError):
                create_private_directory(parent, 'cabinet-1')
            self.assertEqual((profile/'marker').read_text(), 'owned')
