from unittest import TestCase
from unittest.mock import patch
import cabinet_prepare as cp
from tests import test_cabinet_prepare as fixtures


class TestCabinetSettings(TestCase):
    setUp = fixtures.TestCabinetPrepare.setUp

    def test_inventory_and_opt_in_tuning(self):
        ini = self.exes[0].parent/'inis/PCSX2.ini'
        with ini.open('a') as out:
            out.write('[EmuCore/CPU]\nExampleTuning=2\nDumpPath=secret-location\n[Unknown]\nToken=secret-value\n')
        (self.exes[0].parent/'gamesettings').mkdir()
        with patch.object(cp, 'load_table', return_value=self.table):
            report, files, _ = cp.build_plan(self.exes, self.manifest, self.elf, 'jp', self.output)
            extra, extra_files, _ = cp.build_plan(self.exes, self.manifest, self.elf, 'jp', self.output, extra_tuning=True)
        inventory = report['cabinets'][0]['settings_inventory']
        self.assertIn('EmuCore/CPU/ExampleTuning', inventory['not_in_generated_config'])
        self.assertIn('gamesettings', inventory['unimported_local_asset_directories'])
        self.assertNotIn('secret-value', str(inventory))
        self.assertNotIn('secret-location', str(inventory))
        from pathlib import Path
        rel = Path('pine_cabinet_pcb1/inis/PCSX2.ini')
        self.assertNotIn(b'ExampleTuning', files[rel])
        self.assertIn(b'ExampleTuning=2', extra_files[rel])
        self.assertNotIn(b'DumpPath', extra_files[rel])
        self.assertIn('EmuCore/CPU/ExampleTuning', extra['cabinets'][0]['settings_inventory']['present_in_generated_config'])
