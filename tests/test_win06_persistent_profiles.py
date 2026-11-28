"""Persistent group lifecycle contracts; native launch remains separately gated."""
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import Mock

from platforms.windows_profiles import GeneratedProfiles
from platforms.windows_persistent_profiles import (
    initialize, register_existing, PersistentGroup, run_group, recover_after_reboot,
)
from platforms.windows_launch import prepare_launches


class LeasePool:
    def __init__(self):
        self.held = set()

    def lock(self, path):
        if path in self.held:
            raise BlockingIOError('group lease held')
        self.held.add(path)
        lease = Mock()
        lease.close.side_effect = lambda: self.held.remove(path)
        return lease


def create_directory(parent, name):
    path = parent/name
    path.mkdir()
    return path


def profiles(parent, *, name):
    return GeneratedProfiles(parent, name=name, create=create_directory)


class PersistentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name).resolve()
        self.parent = root/'groups'
        self.parent.mkdir()
        self.source = root/'source'
        (self.source/'inis').mkdir(parents=True)
        (self.source/'inis'/'PCSX2.ini').write_text(
            '[EmuCore]\nEnablePINE=true\nPINESlot=28011\n'
            '[Folders]\nMemoryCards=memcards\n', encoding='utf-8')
        (self.source/'memcards').mkdir()
        (self.source/'memcards'/'card.ps2').write_bytes(b'initial')
        (self.source/'game').mkdir()
        self.arcade = self.source/'game'/'cobra.acgame'
        self.arcade.write_text('[game]\ngameid=NM00036\n[data]\nsram=sram.bin\n',
                               encoding='utf-8')
        (self.arcade.parent/'NM00036').mkdir()
        (self.arcade.parent/'NM00036'/'sram.bin').write_bytes(b'sram')
        self.disc = root/'disc.iso'
        self.disc.touch()
        install = root/'install'
        install.mkdir()
        self.exe = install/'pcsx2x6-qt.exe'
        self.exe.touch()
        self.pool = LeasePool()

    def init(self, game=None):
        return initialize(self.parent, 'test-group', self.exe,
                          [(self.source, game or self.disc)]*2,
                          confirmed=True, profiles_factory=profiles,
                          check_profile=lambda _: None)

    def open(self, parent=None, name='test-group'):
        return PersistentGroup(parent or self.parent, name,
                               lock=self.pool.lock, check_profile=lambda _: None)

    def recover(self, confirmed=True):
        return recover_after_reboot(self.parent, 'test-group',
                                    confirmed_reboot=confirmed, lock=self.pool.lock,
                                    check_profile=lambda _: None)

    def test_reuse_does_not_recopy_or_reset_cards(self):
        root = self.init(self.arcade)
        with self.open() as group:
            a, b = (p for p, _ in group.pairs)
            group.begin()
            (a/'memcards'/'card.ps2').write_bytes(b'calibrated')
            (a/'game'/'NM00036'/'sram.bin').write_bytes(b'cabinet one')
            group.finish(cleanup_confirmed=True)
        with self.open() as group:
            self.assertEqual(tuple(p for p, _ in group.pairs), (a, b))
            self.assertEqual((a/'memcards'/'card.ps2').read_bytes(), b'calibrated')
            self.assertEqual((a/'game'/'NM00036'/'sram.bin').read_bytes(), b'cabinet one')
            self.assertEqual((b/'game'/'NM00036'/'sram.bin').read_bytes(), b'sram')
            self.assertEqual((self.source/'memcards'/'card.ps2').read_bytes(), b'initial')
            self.assertEqual(group.pairs[0][1], a/'game'/'cobra.acgame')
        with self.assertRaises(OSError):
            self.init(self.arcade)
        self.assertTrue(root.exists())

    def test_shared_retail_image_and_exclusive_group_lease(self):
        self.init()
        with self.open() as group:
            self.assertEqual([game for _, game in group.pairs], [self.disc]*2)
            with self.assertRaises(BlockingIOError):
                self.open()
            with self.assertRaises(BlockingIOError):
                self.recover()
        with self.open():
            pass

    def test_dirty_marker_survives_context_exit_and_requires_confirmation(self):
        self.init()
        with self.open() as group:
            group.begin()
            with self.assertRaises(RuntimeError):
                group.finish(cleanup_confirmed=False)
        with self.assertRaisesRegex(RuntimeError, 'disposal unconfirmed'):
            self.open()
        with self.assertRaises(ValueError):
            self.recover(False)
        self.assertTrue(self.recover())
        self.assertFalse(self.recover())
        with self.open():
            pass

    def test_malformed_manifest_refused_and_lease_released(self):
        root = self.init()
        (root/'.pinelink-group.json').write_text('{}', encoding='utf-8')
        with self.assertRaises(ValueError):
            self.open()
        self.assertFalse(self.pool.held)

    def cohort(self):
        cohort = Mock()
        def factory(executable, pairs, **kwargs):
            cohort.plans = prepare_launches(executable, pairs)
            cohort.instance_status.return_value = {p.port: ('running', None) for p in cohort.plans}
            self.assertIn('instance_env', kwargs)
            self.assertTrue(kwargs['automatic_ports'])
            return cohort
        cohort.state = 'closed'
        return cohort, factory

    def run_once(self, factory, **kwargs):
        return run_group(self.parent, 'test-group', group_factory=self.open,
                         cohort_factory=factory,
                         sleep=Mock(side_effect=KeyboardInterrupt),
                         notify=Mock(), **kwargs)

    def test_normal_stop_preserves_group_and_clears_marker(self):
        self.init()
        cohort, factory = self.cohort()
        self.run_once(factory)
        cohort.start.assert_called_once_with()
        self.assertEqual(cohort.wait_ready.call_count, 2)
        cohort.close.assert_called_once_with()
        with self.open():
            pass

    def test_startup_error_after_confirmed_disposal_allows_reuse(self):
        self.init()
        cohort, factory = self.cohort()
        cohort.wait_ready.side_effect = TimeoutError('not ready')
        with self.assertRaises(TimeoutError):
            self.run_once(factory)
        cohort.close.assert_called_once_with()
        with self.open():
            pass

    def test_unconfirmed_disposal_blocks_restart(self):
        root = self.init()
        cohort, factory = self.cohort()
        cohort.close.side_effect = TimeoutError('still alive')
        with self.assertRaises(TimeoutError):
            self.run_once(factory)
        self.assertTrue((root/'.pinelink-run-pending').exists())
        with self.assertRaisesRegex(RuntimeError, 'disposal unconfirmed'):
            self.open()
        self.assertTrue((root/'cabinet-1'/'memcards'/'card.ps2').exists())


    def existing_profiles(self, *, duplicate_ports=False):
        root = self.parent/'existing'
        root.mkdir()
        pairs = []
        for i, name in enumerate(('left cabinet', 'right cabinet')):
            profile = root/name
            (profile/'inis').mkdir(parents=True)
            ini = profile/'inis'/'PCSX2.ini'
            ini.write_text('[EmuCore]\nEnablePINE=true\nPINESlot='
                           + str(28011+(0 if duplicate_ports else i)) + '\n',
                           encoding='utf-8')
            (profile/'memcards').mkdir()
            (profile/'memcards'/'card.ps2').write_bytes(b'existing')
            pairs.append((profile, self.disc))
        return root, pairs

    def register(self, pairs):
        return register_existing(self.parent, 'existing', self.exe, pairs,
                                 confirmed=True, lock=self.pool.lock,
                                 check_profile=lambda _: None)

    def test_zero_copy_registration_leaves_existing_files_unchanged(self):
        root, pairs = self.existing_profiles()
        before = {p: (p.read_bytes(), p.stat().st_ino)
                  for p in root.rglob('*') if p.is_file()}
        self.assertEqual(self.register(pairs), root)
        for p, stamp in before.items():
            self.assertEqual((p.read_bytes(), p.stat().st_ino), stamp)
        with self.open(name='existing') as group:
            self.assertTrue(group.registered)
            self.assertFalse(group.automatic_ports)
            self.assertEqual(group.pairs, tuple(pairs))
        after = {p: (p.read_bytes(), p.stat().st_ino) for p in before}
        self.assertEqual(before, after)
        with self.assertRaises(ValueError):
            self.register(pairs)

    def test_registration_requires_unique_existing_ports(self):
        root, pairs = self.existing_profiles(duplicate_ports=True)
        with self.assertRaises(ValueError):
            self.register(pairs)
        self.assertFalse((root/'.pinelink-group.json').exists())
        self.assertFalse(self.pool.held)

    def test_registered_group_rejects_automatic_ini_edits(self):
        root, pairs = self.existing_profiles()
        self.register(pairs)
        cohort = Mock()
        with self.assertRaisesRegex(ValueError, 'no INI edits'):
            run_group(self.parent, 'existing', automatic_ports=True,
                      group_factory=self.open, cohort_factory=cohort)
        cohort.assert_not_called()
        self.assertFalse((root/'.pinelink-run-pending').exists())

    def test_registered_run_uses_fixed_ports(self):
        root, pairs = self.existing_profiles()
        self.register(pairs)
        cohort = Mock(state='closed')
        cohort.plans = prepare_launches(self.exe, pairs)
        cohort.instance_status.return_value = {p.port: ('running', None)
                                               for p in cohort.plans}
        factory = Mock(return_value=cohort)
        run_group(self.parent, 'existing', group_factory=self.open,
                  cohort_factory=factory, sleep=Mock(side_effect=KeyboardInterrupt),
                  notify=Mock())
        self.assertFalse(factory.call_args.kwargs['automatic_ports'])
        self.assertFalse((root/'.pinelink-run-pending').exists())


@unittest.skipUnless(sys.platform == 'win32', 'native Windows required')
class NativePersistentTests(unittest.TestCase):
    def test_private_persistent_group_and_native_lease(self):
        from platforms.windows_profile import inspect_dacl
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            parent = root/'groups'
            parent.mkdir()
            template = root/'template'
            (template/'inis').mkdir(parents=True)
            (template/'inis'/'PCSX2.ini').write_text(
                '[EmuCore]\nEnablePINE=true\nPINESlot=28011\n', encoding='utf-8')
            exe = root/'emulator'/'pcsx2-qt.exe'
            exe.parent.mkdir()
            exe.touch()
            game = root/'game.iso'
            game.touch()
            group_root = initialize(parent, 'native-test', exe, [(template, game)]*2,
                                    confirmed=True)
            self.assertTrue(inspect_dacl(group_root)[0])
            with PersistentGroup(parent, 'native-test') as group:
                with self.assertRaises(BlockingIOError):
                    PersistentGroup(parent, 'native-test')
                a, b = (p for p, _ in group.pairs)
                self.assertTrue(inspect_dacl(a)[0])
                self.assertTrue(inspect_dacl(b)[0])
                group.begin()
                (a/'memcards'/'native.bin').write_bytes(b'persist')
                group.finish(cleanup_confirmed=True)
            with PersistentGroup(parent, 'native-test') as group:
                self.assertEqual((a/'memcards'/'native.bin').read_bytes(), b'persist')
                self.assertFalse((b/'memcards'/'native.bin').exists())
