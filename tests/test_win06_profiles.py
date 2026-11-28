"""WIN-06 profile contract tests, including native lock/ACL qualification."""
from pathlib import Path
import os
import sys
import tempfile
import unittest
from unittest.mock import Mock

from platforms.windows_paths import relative_parts, scan_tree
from platforms.windows_profiles import GeneratedProfiles, validate_arcade
from platforms.windows_launch import prepare_launches
from tools.win06_qualify import qualify


def create_for_test(parent, name):
    path = parent/name
    path.mkdir()
    return path


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.template = self.base/'source profile'
        (self.template/'inis').mkdir(parents=True)
        self.ini = self.template/'inis'/'PCSX2.ini'
        self.ini.write_text('[EmuCore]\nEnablePINE=false\nPINESlot=28000\n'
                            '[Folders]\nMemoryCards=memcards\n'
                            '[MemoryCards]\nSlot1_Filename=card.ps2\n', encoding='utf-8')
        for name in ('memcards', 'logs', 'game'):
            (self.template/name).mkdir()
        (self.template/'memcards'/'card.ps2').write_bytes(b'original card')
        (self.template/'logs'/'old.txt').write_bytes(b'old log')
        self.manifest = self.template/'game'/'cobra.acgame'
        self.manifest.write_text('[game]\ngameid=NM00036\n[data]\n'
                                 'sram=sram.bin\ndongle=card.ps2\n', encoding='utf-8')
        (self.manifest.parent/'sram.bin').write_bytes(b'original sram')
        (self.manifest.parent/'NM00036').mkdir()
        (self.manifest.parent/'NM00036'/'sram.bin').write_bytes(b'original settings')
        self.disc = self.base/'retail.iso'
        self.disc.touch()
        (self.base/'install').mkdir()
        self.exe = self.base/'install'/'pcsx2x6-qt.exe'
        self.exe.touch()
        self.parent = self.base/'generated'
        self.parent.mkdir()

    def new(self):
        return GeneratedProfiles(self.parent, create=create_for_test)

    def test_two_independent_copies_and_guarded_removal(self):
        original = self.ini.read_bytes()
        group = self.new()
        pairs = group.provision([(self.template, self.manifest)]*2)
        (a, game_a), (b, game_b) = pairs
        self.assertNotEqual(a, b)
        self.assertEqual(game_a.parent, a/'game')
        self.assertEqual(game_b.parent, b/'game')
        self.assertEqual(self.ini.read_bytes(), original)
        self.assertEqual(tuple(p.port for p in prepare_launches(self.exe, pairs)), (28011, 28012))
        self.assertNotEqual(group.environments[a]['TEMP'], group.environments[b]['TEMP'])
        self.assertNotEqual(group.environments[a]['APPDATA'], group.environments[b]['APPDATA'])
        self.assertFalse((a/'logs'/'old.txt').exists())
        (a/'memcards'/'card.ps2').write_bytes(b'changed')
        (a/'game'/'NM00036'/'sram.bin').write_bytes(b'changed')
        self.assertEqual((b/'memcards'/'card.ps2').read_bytes(), b'original card')
        self.assertEqual((self.template/'memcards'/'card.ps2').read_bytes(), b'original card')
        self.assertEqual((b/'game'/'NM00036'/'sram.bin').read_bytes(), b'original settings')
        self.assertEqual((self.template/'game'/'NM00036'/'sram.bin').read_bytes(), b'original settings')
        with self.assertRaises(RuntimeError):
            group.discard()
        group.discard(cleanup_confirmed=True)
        self.assertFalse(group.root.exists())
        self.assertTrue(self.template.exists())
        self.assertTrue(self.manifest.exists())

    def test_selective_retail_seeds_copy_only_requested_files(self):
        (self.template/'unrelated.iso').write_bytes(b'large media placeholder')
        (self.template/'memcards'/'other.ps2').write_bytes(b'unselected')
        before = (self.template/'memcards'/'card.ps2').read_bytes()
        group = self.new()
        pairs = group.provision([(self.template, self.disc)]*2,
                                seed_files=['memcards/card.ps2'])
        for root, game in pairs:
            self.assertEqual(game, self.disc)
            self.assertTrue((root/'inis'/'PCSX2.ini').is_file())
            self.assertEqual((root/'memcards'/'card.ps2').read_bytes(), before)
            self.assertFalse((root/'memcards'/'other.ps2').exists())
            self.assertFalse((root/'unrelated.iso').exists())
            self.assertFalse((root/'game').exists())
        self.assertEqual((self.template/'memcards'/'card.ps2').read_bytes(), before)

    def test_selective_seeds_refuse_missing_unsafe_or_arcade_inputs(self):
        for seed in ('../outside', 'logs/old.txt', 'missing.bin', 'memcards'):
            with self.subTest(seed=seed), self.assertRaises(ValueError):
                self.new().provision([(self.template, self.disc)]*2, seed_files=[seed])
        with self.assertRaises(ValueError):
            self.new().provision([(self.template, self.manifest)]*2, seed_files=[])

    def test_windows_path_spellings(self):
        for value in ('C:foo', 'C:\\foo', '\\\\server\\share', '..\\other', 'a/../b',
                      'a:stream', 'NUL.bin', 'COM1', 'a.', 'a ', 'a//b', '/root', '.'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                relative_parts(value)
        self.assertEqual(relative_parts('some\\新 folder'), ('some', '新 folder'))

    def test_external_arcade_manifest_refused(self):
        outside = self.base/'external.acgame'
        outside.write_bytes(self.manifest.read_bytes())
        with self.assertRaises(ValueError):
            self.new().provision([(self.template, outside)]*2)

    def test_arcade_external_writable_path_refused(self):
        self.manifest.write_text('[game]\ngameid=NM00036\n[data]\nsram=..\\shared.bin\n',
                                 encoding='utf-8')
        with self.assertRaises(ValueError):
            self.new().provision([(self.template, self.manifest)]*2)

    def test_external_memory_card_and_game_override_refused(self):
        (self.template/'gamesettings').mkdir()
        override = self.template/'gamesettings'/'a.ini'
        override.write_text('[MemoryCards]\nSlot1_Filename=C:\\shared.ps2\n', encoding='utf-8')
        with self.assertRaises(ValueError):
            self.new().provision([(self.template, self.disc)]*2)

    def test_shared_file_refused(self):
        source = self.template/'memcards'/'card.ps2'
        try:
            os.link(source, self.base/'shared.ps2')
        except OSError as exc:
            self.skipTest(f'hard links unavailable: {exc}')
        with self.assertRaises(ValueError):
            self.new().provision([(self.template, self.disc)]*2)

    @unittest.skipIf(sys.platform == 'win32', 'symlink privilege varies on Windows')
    def test_symlink_and_missing_child_under_link_refused(self):
        (self.template/'alias').symlink_to(self.parent, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.new().provision([(self.template, self.disc)]*2)

    def test_profile_overlap_and_cross_cabinet_game_refused(self):
        group = self.new()
        with self.assertRaises(ValueError):
            group.provision([(self.base, self.disc)]*2)
        group = self.new()
        pairs = group.provision([(self.template, self.disc)]*2)
        (a, _), (b, _) = pairs
        private_game = a/'private.iso'
        private_game.touch()
        with self.assertRaises(ValueError):
            prepare_launches(self.exe, [(a, self.disc), (b, private_game)])

    def test_cleanup_refuses_replacement(self):
        group = self.new()
        original = group.root
        original.rename(original.with_name('moved'))
        original.mkdir()
        marker = original/'user-data'
        marker.touch()
        with self.assertRaises(RuntimeError):
            group.discard(cleanup_confirmed=True)
        self.assertTrue(marker.exists())

    def test_qualification_retains_failed_or_uncertain_profiles(self):
        factory = lambda parent: GeneratedProfiles(parent, create=create_for_test)
        for outcome in ({'pass': False, 'cleanup_confirmed': False},
                        {'pass': True, 'cleanup_confirmed': False},
                        {'pass': True, 'cleanup_confirmed': True}):
            runner = Mock(return_value=outcome)
            report = qualify(self.exe, self.parent, [(self.template, self.disc)]*2,
                             confirmed=True, launch=True, discard=True,
                             profiles_factory=factory, runner=runner)
            self.assertEqual(report['discarded'], outcome['pass'] and outcome['cleanup_confirmed'])
            self.assertEqual(Path(report['generated_root']).exists(), not report['discarded'])
            self.assertTrue(runner.call_args.kwargs['automatic_ports'])


@unittest.skipUnless(sys.platform == 'win32', 'native Windows required')
class NativeProfileIsolationTests(unittest.TestCase):
    def test_exclusive_lock_contention_across_independent_profiles(self):
        from platforms.windows_profile import create_private_directory, inspect_dacl
        from platforms.windows_native import lock_profile
        with tempfile.TemporaryDirectory() as temp:
            parent = Path(temp).resolve()
            a = create_private_directory(parent, 'a')
            b = create_private_directory(parent, 'b')
            first = lock_profile(a/'.pinelink-qualification.lock')
            try:
                second = lock_profile(b/'.pinelink-qualification.lock')
                try:
                    with self.assertRaises(BlockingIOError):
                        lock_profile(a/'.pinelink-qualification.lock')
                    with self.assertRaises(BlockingIOError):
                        lock_profile(b/'.pinelink-qualification.lock')
                finally:
                    second.close()
            finally:
                first.close()
            lock_profile(a/'.pinelink-qualification.lock').close()
            self.assertTrue(inspect_dacl(a)[0])
            self.assertTrue(inspect_dacl(b)[0])

    def test_native_junction_rejected(self):
        import subprocess
        with tempfile.TemporaryDirectory() as temp:
            parent = Path(temp).resolve()
            root = parent/'profile'
            root.mkdir()
            outside = parent/'outside'
            outside.mkdir()
            junction = root/'junction'
            result = subprocess.run(['cmd.exe', '/d', '/c', 'mklink', '/J',
                                     str(junction), str(outside)],
                                    capture_output=True, text=True)
            if result.returncode:
                self.skipTest('junction creation unavailable')
            with self.assertRaises(ValueError):
                scan_tree(root)
            junction.rmdir()
