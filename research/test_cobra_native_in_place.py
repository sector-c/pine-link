"""In-place beta preflight and reversible settings tests; no emulator writes."""
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import Mock

from research.cobra_native_in_place import (InPlacePair, selected_ini, startup_ini,
                                            wait_inactive, EmulatorsActive, require_inactive)


class InPlaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.out = self.root/'logs'
        self.out.mkdir()
        self.exes, self.games, self.inis = [], [], []
        self.ports = (28011, 28012)
        self.original = {}
        self.launch = Mock()
        self.inactive = Mock()
        self.emit = Mock()
        for i, port in enumerate(self.ports):
            root = self.root/f'emu{i}'
            (root/'inis').mkdir(parents=True)
            (root/'memcards').mkdir()
            exe = root/'pcsx2-qt.exe'
            exe.touch()
            ini = root/'inis/PCSX2.ini'
            original = ('[EmuCore]\r\nEnablePINE=true\r\nPINESlot='+str(port)+'\r\n'
                        '[UI]\r\nStartPaused=false\r\n[Folders]\r\nMemoryCards=memcards\r\n'
                        '[GameList]\r\nRecursivePaths=D:\\ROMs\r\nRecursivePaths=E:\\Games\r\n'
                        '[Pad1]\r\nCross=Keyboard/X\r\nCross=SDL-0/A\r\n').encode()
            ini.write_bytes(original)
            (root/'memcards/dongle.ps2').write_bytes(b'dongle')
            game = self.root/f'game{i}'
            game.mkdir()
            (game/'boot.elf').write_bytes(b'elf')
            (game/'media.chd').write_bytes(b'chd')
            sram = bytearray(32768)
            for offset in (0, 0x1360):
                struct.pack_into('<I', sram, offset+0x1bc, i)
                struct.pack_into('<I', sram, offset+0x1354, 0xaa55aa55)
            (game/'sram.bin').write_bytes(sram)
            manifest = game/'cobra.acgame'
            manifest.write_text('[game]\ngameid=NM00021\nplatform=256\n'
                                '[data]\nsubdir=.\nelf=boot.elf\nmediasrc=media.chd\n'
                                'sram=sram.bin\ndongle=dongle.ps2\n', encoding='utf-8')
            self.exes.append(exe)
            self.games.append(manifest)
            self.inis.append(ini)
            self.original[ini] = original

    def pair(self):
        return InPlacePair(self.exes, self.games, self.ports, self.out, self.emit,
                           inactive=self.inactive, launch=self.launch)

    def test_existing_installations_and_lists_survive(self):
        pair = self.pair()
        self.assertEqual(pair.preflight(), pair.plans)
        self.assertEqual(list(self.out.iterdir()), [])
        for plan, exe, game in zip(pair.plans, self.exes, self.games):
            self.assertEqual(plan.argv[0], str(exe))
            self.assertEqual(plan.argv[-1], str(game))
            self.assertEqual(plan.profile, exe.parent)
            self.assertIn('-portable', plan.argv)
        try:
            for plan in pair.plans:
                pair.launch(plan.argv, cwd=plan.profile)
            self.assertEqual(self.launch.call_count, 2)
            self.assertEqual(len(list(self.out.iterdir())), 2)
            for i, ini in enumerate(self.inis, 1):
                raw = ini.read_bytes()
                self.assertIn(b'StartPaused=true\r\n', raw)
                self.assertNotIn(b'StartPaused=false', raw)
                self.assertIn(b'RecursivePaths=D:\\ROMs\r\nRecursivePaths=E:\\Games', raw)
                self.assertIn(b'Cross=Keyboard/X\r\nCross=SDL-0/A', raw)
                self.assertEqual((self.out/f'PCB{i}-PCSX2.ini.original').read_bytes(), self.original[ini])
        finally:
            pair.restore()
        self.assertFalse(pair.touched)
        for ini, raw in self.original.items():
            self.assertEqual(ini.read_bytes(), raw)

    def test_failed_launch_can_restore_originals(self):
        pair = self.pair()
        self.launch.side_effect = OSError('launch failed')
        with self.assertRaises(OSError):
            pair.launch(pair.plans[0].argv, cwd=pair.plans[0].profile)
        self.assertEqual(len(pair.touched), 2)
        pair.restore()
        for ini, raw in self.original.items():
            self.assertEqual(ini.read_bytes(), raw)

    def test_preflight_drift_refused(self):
        pair = self.pair()
        self.inis[1].write_bytes(self.original[self.inis[1]] + b'; changed\r\n')
        with self.assertRaisesRegex(RuntimeError, 'configuration changed'):
            pair.launch(pair.plans[0].argv, cwd=pair.plans[0].profile)
        self.assertFalse(pair.touched)
        self.launch.assert_not_called()

    def test_duplicate_critical_scalar_rejected(self):
        ini = self.inis[0]
        ini.write_bytes(self.original[ini].replace(b'PINESlot=28011', b'PINESlot=28011\r\nPINESlot=28012'))
        with self.assertRaisesRegex(ValueError, 'ambiguous EmuCore/PINESlot'):
            selected_ini(ini)

    def test_bom_comments_and_duplicate_bindings(self):
        raw = (b'\xef\xbb\xbf[Hotkeys]\r\n; note\r\nTogglePause=Keyboard/Z\r\n'
               b'TogglePause=SDL-0/X\r\nOther=Keyboard/Y')
        result = startup_ini(raw)
        self.assertTrue(result.startswith(b'\xef\xbb\xbf'))
        self.assertIn(b'; note\r\n', result)
        self.assertIn(b'Other=Keyboard/Y\r\n', result)
        self.assertEqual(result.count(b'TogglePause='), 1)
        self.assertIn(b'TogglePause=Keyboard/Space', result)

    def test_cleanup_waits_for_process_listing_to_clear(self):
        elapsed = [0.]
        inactive = Mock(side_effect=[EmulatorsActive('closing'), EmulatorsActive('closing'), None])
        wait_inactive(self.exes, inactive, clock=lambda: elapsed[0],
                      sleep=lambda delay: elapsed.__setitem__(0, elapsed[0]+delay))
        self.assertEqual(inactive.call_count, 3)
        self.assertAlmostEqual(elapsed[0], .4)

    def test_cleanup_never_restores_while_emulator_still_listed(self):
        pair = self.pair()
        pair.launch(pair.plans[0].argv, cwd=pair.plans[0].profile)
        from unittest.mock import patch
        self.inactive.side_effect = EmulatorsActive('still running')
        with patch('research.cobra_native_in_place.wait_inactive',
                   side_effect=RuntimeError('original INI backups retained')):
            with self.assertRaisesRegex(RuntimeError, 'backups retained'):
                pair.restore()
        self.assertEqual(len(pair.touched), 2)
        self.inactive.side_effect = None
        pair.restore()
        for ini, raw in self.original.items():
            self.assertEqual(ini.read_bytes(), raw)

    def test_inactive_ignores_other_install_with_same_image_name(self):
        from unittest.mock import patch
        other = self.root/'other'/'pcsx2-qt.exe'
        with patch('research.cobra_native_in_place.subprocess.run') as run:
            run.return_value.stdout = '"pcsx2-qt.exe","1234","Console","1","10 K"\n'
            require_inactive(self.exes, image_path=lambda pid: other)
            require_inactive(self.exes, image_path=lambda pid: None)
            with self.assertRaisesRegex(EmulatorsActive, 'PID 1234'):
                require_inactive(self.exes, image_path=lambda pid: self.exes[0])
            with self.assertRaises(EmulatorsActive):
                require_inactive(self.exes, image_path=Mock(side_effect=OSError('denied')))
