import tempfile
import unittest
from pathlib import Path
from cabinet_preflight import inspect, plan, portable_root

INI = '''[EmuCore]
EnablePINE=false
PINESlot=28011
[Folders]
Bios=D:\\Library\\BIOS
MemoryCards=D:\\Library\\Cards
[UI]
StartPaused=false
'''
MANIFEST = '''[game]
gameid=NM00021
[data]
subdir=NM00021
elf=boot.elf
mediasrc=cbr1-ha.chd
dongle=CBR1.ps2
'''


class TestCabinetPreflight(unittest.TestCase):
    def inspect(self, ini=INI, manifest=MANIFEST, root='C:/Left', location='D:/Library/NM00021.acgame'):
        return inspect(ini, manifest, root, location, True)

    def test_shared_source(self):
        a, b = self.inspect(), self.inspect(root='C:/Right')
        report = plan([a, b], True)
        self.assertTrue(report['shared_chd'])
        self.assertIn('shared writable asset: sram / sram', report['issues'])
        self.assertIn('shared writable asset: dongle / dongle', report['issues'])
        self.assertIn('cabinet folder overlap: Bios / Bios', report['issues'])
        self.assertIn('duplicate PINE slot', report['issues'])
        self.assertFalse(report['ready_to_launch'])

    def test_generated_name_preview(self):
        report = plan([self.inspect(), self.inspect(root='C:/Right')], True)
        names = report['proposed_generated_names']
        self.assertEqual(names['root'], 'pine_cabinets')
        self.assertEqual(names['metadata'], 'pine_session.json')
        for i, cabinet in enumerate(names['cabinets'], 1):
            self.assertTrue(all(name.startswith('pine_') for name in cabinet.values()))
            self.assertEqual(cabinet['sram'], f'pine_sram_pcb{i}.bin')
        self.assertNotEqual(names['cabinets'][0]['manifest'], names['cabinets'][1]['manifest'])
        self.assertFalse(report['ready_to_launch'])

    def test_absolute_media_private_sram(self):
        a = self.inspect(manifest=MANIFEST.replace('cbr1-ha.chd', 'D:/Library/NM00021/cbr1-ha.chd'), location='C:/Left/game.acgame')
        b = self.inspect(manifest=MANIFEST.replace('cbr1-ha.chd', 'd:/library/nm00021/cbr1-ha.chd'), root='C:/Right', location='C:/Right/game.acgame')
        report = plan([a, b], True)
        self.assertTrue(report['shared_chd'])
        self.assertNotIn('shared writable asset: sram / sram', report['issues'])

    def test_qt_list_keys_and_ambiguous_settings(self):
        self.inspect(ini=INI + '[GameList]\nRecursivePaths=A\nRecursivePaths=B\n')
        with self.assertRaises(Exception) as error:
            self.inspect(ini=INI.replace('PINESlot=28011', 'PINESlot=28011\nPINESlot=28012'))
        self.assertIn('already exists', str(error.exception))

    def test_configured_card_alias(self):
        ini = INI + '[MemoryCards]\nSlot1_Filename=CBR1.ps2\n'
        a = self.inspect(ini=ini)
        b = self.inspect(root='C:/Right')
        self.assertIn('shared writable asset: configured_slot1_filename / dongle', plan([a,b], True)['issues'])

    def test_wrong_game_and_non_chd(self):
        for manifest in (MANIFEST.replace('NM00021', 'NM00012'), MANIFEST.replace('.chd', '.raw')):
            with self.assertRaises(ValueError):
                self.inspect(manifest=manifest)

    def test_absolute_sram_refused(self):
        with self.assertRaises(ValueError):
            self.inspect(manifest=MANIFEST + 'sram=D:/sram.bin\n')

    def test_drive_relative_refused(self):
        with self.assertRaises(ValueError):
            self.inspect(manifest=MANIFEST.replace('cbr1-ha.chd', 'D:game.chd'))

    def test_nested_folder_alias(self):
        a = self.inspect()
        b = self.inspect(ini=INI.replace('D:\\Library\\Cards', 'd:/library/bios/sub'), root='C:/Right')
        self.assertIn('cabinet folder overlap: Bios / MemoryCards', plan([a, b], True)['issues'])

    def test_portable_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                portable_root(root)
            (root / 'portable.ini').touch()
            self.assertEqual(portable_root(root), root.resolve())
            (root / 'profile').mkdir()
            (root / 'portable.txt').write_text('profile\n')
            self.assertEqual(portable_root(root), (root / 'profile').resolve())
            (root / 'portable.txt').write_text('..')
            with self.assertRaises(ValueError):
                portable_root(root)

    def test_private_clean_lexical_plan_not_authorization(self):
        ini = '[EmuCore]\nEnablePINE=true\nPINESlot=28011\n'
        a = self.inspect(ini=ini, location='C:/Left/game.acgame')
        b = self.inspect(ini=ini.replace('28011', '28012'), root='C:/Right', location='C:/Right/game.acgame')
        report = plan([a,b], True)
        self.assertEqual(report['issues'], [])
        self.assertFalse(report['ready_to_launch'])


if __name__ == '__main__':
    unittest.main()
