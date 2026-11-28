from pathlib import Path
import tempfile
import unittest

from platforms.windows_launch import prepare_launches


class LaunchPlanTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        install = self.root/'emulator install'; install.mkdir()
        self.exe = install/'pcsx2-qt.exe'; self.exe.touch()
        self.game = self.root/'game disc.iso'; self.game.touch()
        self.profiles = tuple(self.root/name for name in ('cabinet a', 'cabinet b'))
        for i, root in enumerate(self.profiles):
            (root/'inis').mkdir(parents=True)
            self.configure(root, 28011+i)

    def configure(self, root, port, *, enable='true', folder='memcards'):
        (root/'inis'/'PCSX2.ini').write_text(
            f'[EmuCore]\nEnablePINE={enable}\nPINESlot={port}\n[Folders]\nMemoryCards={folder}\n', encoding='utf-8')

    def plan(self, profiles=None):
        return prepare_launches(self.exe, ((root, self.game) for root in (profiles or self.profiles)))

    def test_explicit_arguments_and_read_only(self):
        ini = self.profiles[0]/'inis'/'PCSX2.ini'
        before = ini.read_bytes()
        plans = self.plan()
        self.assertEqual(tuple(p.port for p in plans), (28011, 28012))
        self.assertEqual(plans[0].argv, (str(self.exe), '-batch', '-datapath', str(self.profiles[0]),
                                         '-nofullscreen', '--', str(self.game)))
        self.assertEqual(ini.read_bytes(), before)

    def test_duplicate_ports_and_profiles(self):
        with self.assertRaises(ValueError):
            self.plan((self.profiles[0], self.profiles[0]))
        self.configure(self.profiles[1], 28011)
        with self.assertRaises(ValueError):
            self.plan()

    def test_disabled_pine_and_external_folders(self):
        self.configure(self.profiles[1], 28012, enable='false')
        with self.assertRaises(ValueError):
            self.plan()
        self.configure(self.profiles[1], 28012, folder='../outside')
        with self.assertRaises(ValueError):
            self.plan()

    def test_portable_override(self):
        (self.exe.parent/'portable.txt').touch()
        with self.assertRaises(ValueError):
            self.plan()
