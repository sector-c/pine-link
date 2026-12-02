"""Normal PiNE.LINK dispatch to owned, PINE-only GT3 (no real guest writes)."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from hub.gt3_normal import configured_args
from pine_link import main


class NormalGt3EntrypointTests(unittest.TestCase):
    def make_config(self, folder, *, enabled=True, disposable=True, extra=''):
        cfg=Path(folder)/'pine_link.ini'
        cfg.write_text(
            '[PiNE.GT3]\n'
            f'enabled = {str(enabled).lower()}\n'
            f'disposable = {str(disposable).lower()}\n'
            'pcsx2 = bin/pcsx2\n'
            'iso = games/GT3.iso\n'
            'profile_1 = profiles/A\n'
            'profile_2 = profiles/B\n'+extra)
        return cfg

    def test_disabled_preserves_regular_hub(self):
        with tempfile.TemporaryDirectory() as d:
            cfg=self.make_config(d,enabled=False)
            self.assertIsNone(configured_args(cfg))
            with patch('hub.config.DEFAULT_CONFIG',cfg), patch('hub.cli.main',return_value=0) as hub, patch('hub.gt3_cli.main') as gt3:
                self.assertEqual(main([]),0)
                hub.assert_called_once_with([])
                gt3.assert_not_called()

    def test_enabled_routes_normal_no_argument_entrypoint(self):
        with tempfile.TemporaryDirectory() as d:
            cfg=self.make_config(d)
            args=configured_args(cfg)
            self.assertEqual(args,['--pcsx2',str(Path(d,'bin/pcsx2').resolve()),
                                   '--iso',str(Path(d,'games/GT3.iso').resolve()),
                                   '--profiles',str(Path(d,'profiles/A').resolve()),
                                   str(Path(d,'profiles/B').resolve()),'--disposable','--auto-start'])
            with patch('hub.config.DEFAULT_CONFIG',cfg), patch('hub.gt3_cli.main',return_value=0) as gt3, patch('hub.cli.main') as hub:
                self.assertEqual(main([]),0)
                gt3.assert_called_once_with(args)
                hub.assert_not_called()

    def test_explicit_manual_mode_keeps_auto_launch_disabled(self):
        with tempfile.TemporaryDirectory() as d:
            cfg=self.make_config(d,extra='auto_start = false\n')
            self.assertNotIn('--auto-start',configured_args(cfg))

    def test_bad_auto_launch_boolean_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            cfg=self.make_config(d,extra='auto_start = maybe\n')
            with self.assertRaises(ValueError):
                configured_args(cfg)

    def test_explicit_gt3_config_routes_with_normal_config_flag(self):
        with tempfile.TemporaryDirectory() as d:
            cfg=self.make_config(d)
            with patch('hub.gt3_cli.main',return_value=0) as gt3:
                self.assertEqual(main(['--config',str(cfg)]),0)
                gt3.assert_called_once_with(configured_args(cfg))

    def test_malformed_enabled_config_fails_without_guest_launch(self):
        with tempfile.TemporaryDirectory() as d:
            cfg=Path(d)/'bad.ini'
            cfg.write_text('[PiNE.GT3\nnope')
            with patch('hub.config.DEFAULT_CONFIG',cfg), patch('hub.gt3_cli.main') as gt3:
                self.assertEqual(main([]),2)
                gt3.assert_not_called()

    def test_explicit_regular_hub_is_never_replaced(self):
        with tempfile.TemporaryDirectory() as d:
            cfg=self.make_config(d)
            with patch('hub.config.DEFAULT_CONFIG',cfg), patch('hub.cli.main',return_value=0) as hub, patch('hub.gt3_cli.main') as gt3:
                self.assertEqual(main(['--hub','--check-config']),0)
                hub.assert_called_once_with(['--check-config'])
                gt3.assert_not_called()

    def test_no_disposable_consent_rejected_without_launch(self):
        with tempfile.TemporaryDirectory() as d:
            cfg=self.make_config(d,disposable=False)
            with self.assertRaisesRegex(ValueError,'disposable=true'):
                configured_args(cfg)
            with patch('hub.config.DEFAULT_CONFIG',cfg), patch('hub.gt3_cli.main') as gt3:
                self.assertEqual(main([]),2)
                gt3.assert_not_called()

    def test_missing_and_gapped_profiles_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            cfg=self.make_config(d)
            cfg.write_text(cfg.read_text().replace(
                'profile_2 = profiles/B\n',
                'profile_2 =\nprofile_3 = profiles/C\n'))
            with self.assertRaisesRegex(ValueError,'contiguous'):
                configured_args(cfg)

    def test_unknown_keys_rejected_when_enabled(self):
        with tempfile.TemporaryDirectory() as d:
            cfg=self.make_config(d,extra='install_to_existing = true\n')
            with self.assertRaisesRegex(ValueError,'unknown PiNE.GT3'):
                configured_args(cfg)

    def test_normal_gt3_still_requires_explicit_managed_guests(self):
        with patch('hub.gt3_cli.main',return_value=0) as gt3:
            self.assertEqual(main(['--gt3','--help']),0)
            gt3.assert_called_once_with(['--help'])


if __name__ == '__main__':
    unittest.main()
