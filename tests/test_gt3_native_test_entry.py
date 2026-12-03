"""Offline configuration admission for the explicit native allocator test."""
import tempfile
import unittest
from pathlib import Path

from hub.gt3_normal import configured_args
from hub.gt3_native_test import validate_profiles


class NativeTestEntryTests(unittest.TestCase):
    def test_config_selects_native_test_without_changing_legacy_default(self):
        with tempfile.TemporaryDirectory() as temp:
            cfg = Path(temp)/'pine_link.ini'
            content = ('[PiNE.GT3]\nenabled=true\ndisposable=true\n'
                       'pcsx2=pcsx2\niso=gt3.iso\nprofile_1=A\nprofile_2=B\n')
            cfg.write_text(content)
            self.assertNotIn('--adapter', configured_args(cfg))
            cfg.write_text(content+'adapter=native-allocator-test\n')
            args = configured_args(cfg)
            self.assertEqual(args[args.index('--adapter')+1], 'native-allocator-test')
            cfg.write_text(content+'adapter=unknown\n')
            with self.assertRaises(ValueError):
                configured_args(cfg)

    def test_native_test_requires_auto_start(self):
        with tempfile.TemporaryDirectory() as temp:
            cfg = Path(temp)/'pine_link.ini'
            cfg.write_text('[PiNE.GT3]\nenabled=true\ndisposable=true\n'
                           'pcsx2=pcsx2\niso=gt3.iso\nprofile_1=A\nprofile_2=B\n'
                           'adapter=native-allocator-test\nauto_start=false\n')
            with self.assertRaisesRegex(ValueError, 'auto_start'):
                configured_args(cfg)

    def test_isolated_profile_admission(self):
        with tempfile.TemporaryDirectory() as temp:
            profiles = tuple(Path(temp)/name for name in ('A','B'))
            for i,p in enumerate(profiles):
                (p/'inis').mkdir(parents=True)
                (p/'inis'/'PCSX2.ini').write_text(
                    '[EmuCore]\nEnablePINE=true\nEnablePatches=false\n'
                    'EnableCheats=false\nEnableWideScreenPatches=false\n'
                    f'PINESlot={28011+i}\n')
            self.assertEqual(validate_profiles(profiles), profiles)
            with self.assertRaises(ValueError):
                validate_profiles((profiles[0], profiles[0]))
            (profiles[1]/'patches').mkdir()
            (profiles[1]/'patches'/'8AA991B0.pnach').write_text('test')
            with self.assertRaisesRegex(ValueError, 'pnach'):
                validate_profiles(profiles)


if __name__ == '__main__':
    unittest.main()
