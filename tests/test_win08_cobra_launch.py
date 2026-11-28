"""Source-derived 0.2.22 path tests; no native emulator execution."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from platforms.windows_launch import prepare_launches, set_disposable_port
from platforms.windows_profiles import GeneratedProfiles


class CobraLaunchTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.exe = self.root/'emulator'/'pcsx2x6.exe'
        self.exe.parent.mkdir()
        self.exe.write_bytes(b'executable fixture')
        self.pairs = []
        for i in range(2):
            cabinet = self.root/f'cabinet-{i}'
            data = cabinet/'PCSX2x6'
            (data/'inis').mkdir(parents=True)
            (data/'memcards').mkdir()
            (data/'memcards'/'dongle.ps2').write_bytes(b'fixture')
            (data/'inis'/'PCSX2.ini').write_text(
                f'[EmuCore]\nEnablePINE=true\nPINESlot={28011+i}\n[UI]\nStartPaused=false\n'
                '[Folders]\nMemoryCards=memcards\n', encoding='utf-8')
            game = cabinet/'games'/'Cobra.acgame'
            assets = game.parent/'NM00021'
            assets.mkdir(parents=True)
            game.write_text('[game]\ngameid=NM00021\nplatform=256\n[data]\n'
                            'subdir=NM00021\nelf=boot.elf\ndongle=dongle.ps2\n'
                            'mediasrc=cobra.chd\nmedia=HDD\n', encoding='utf-8')
            (assets/'boot.elf').write_bytes(b'fixture')
            (assets/'cobra.chd').write_bytes(b'fixture')
            self.pairs.append((cabinet, game))

    def sram(self, i):
        return self.pairs[i][1].parent/'NM00021'/'sram.bin'

    def test_nested_data_root_and_fresh_sram_no_writes(self):
        plans = prepare_launches(self.exe, self.pairs)
        self.assertEqual(tuple(p.port for p in plans), (28011, 28012))
        for plan, (cabinet, game) in zip(plans, self.pairs):
            self.assertEqual(plan.profile, cabinet)
            self.assertEqual(plan.data_root, cabinet/'PCSX2x6')
            self.assertEqual(plan.argv[plan.argv.index('-datapath')+1], str(cabinet))
            self.assertEqual(plan.argv[-1], str(game))
        self.assertFalse(self.sram(0).exists())
        self.assertFalse(self.sram(1).exists())

    def test_existing_sram_retained_and_short_refused(self):
        self.sram(0).write_bytes(bytes(32768))
        self.sram(1).write_bytes(b'B'*32768)
        prepare_launches(self.exe, self.pairs)
        self.assertEqual(self.sram(0).read_bytes(), bytes(32768))
        self.assertEqual(self.sram(1).read_bytes(), b'B'*32768)
        self.sram(1).write_bytes(b'short')
        with self.assertRaises(ValueError):
            prepare_launches(self.exe, self.pairs)
        self.assertEqual(self.sram(1).read_bytes(), b'short')

    def test_wrong_flat_ini_refused(self):
        cabinet = self.pairs[0][0]
        (cabinet/'PCSX2x6'/'inis').rename(cabinet/'inis')
        with self.assertRaises((OSError, ValueError)):
            prepare_launches(self.exe, self.pairs)

    def test_portable_ini_conflict_refused(self):
        (self.exe.parent/'portable.ini').touch()
        with self.assertRaises(ValueError):
            prepare_launches(self.exe, self.pairs)

    def test_slot_edit_targets_actual_nested_ini(self):
        plan = prepare_launches(self.exe, self.pairs)[0]
        set_disposable_port(plan, 28031)
        self.assertIn('PINESlot=28031', (plan.data_root/'inis'/'PCSX2.ini').read_text())
        self.assertFalse((plan.profile/'inis').exists())

    def test_generated_nested_profiles_preserve_sources(self):
        parent = self.root/'generated'
        parent.mkdir()
        def create(parent, name):
            path = parent/name
            path.mkdir()
            return path
        self.sram(0).write_bytes(b'A'*32768)
        source_ini = self.pairs[0][0]/'PCSX2x6'/'inis'/'PCSX2.ini'
        original = source_ini.read_bytes()
        group = GeneratedProfiles(parent, create=create)
        pairs = group.provision(self.pairs)
        plans = prepare_launches(self.exe, pairs)
        self.assertEqual([p.port for p in plans], [28011, 28012])
        self.assertEqual(source_ini.read_bytes(), original)
        self.assertEqual((pairs[0][1].parent/'NM00021'/'sram.bin').read_bytes(), b'A'*32768)
        self.assertFalse((pairs[1][1].parent/'NM00021'/'sram.bin').exists())
        self.assertTrue(all(not (p.profile/'inis').exists() for p in plans))
        self.assertTrue(all((p.data_root/'memcards'/'dongle.ps2').is_file() for p in plans))

    def test_lowercase_gameid_does_not_bypass_nested_layout(self):
        cabinet, game = self.pairs[0]
        game.write_text(game.read_text().replace('gameid=NM00021', 'gameid=nm00021'))
        self.assertEqual(prepare_launches(self.exe, self.pairs)[0].data_root, cabinet/'PCSX2x6')

    def test_missing_dongle_refused(self):
        (self.pairs[0][0]/'PCSX2x6'/'memcards'/'dongle.ps2').unlink()
        with self.assertRaises(ValueError):
            prepare_launches(self.exe, self.pairs)


if __name__ == '__main__':
    unittest.main()
