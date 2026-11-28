import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from pine_config import parse_args
from pine_link import main

class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name) / 'settings.ini'

    def load(self, *args):
        return parse_args(list(args), default_config=self.path)

    def write(self, text):
        self.path.write_text(text, encoding='utf-8')

    def invalid(self, *args):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ex:
            self.load(*args)
        self.assertEqual(ex.exception.code, 2)

    def test_defaults_and_legacy_positionals(self):
        a = self.load()
        self.assertEqual((a.mode, a.a, a.b), ('local', '28011', '28012'))
        a = self.load('28013', '28014')
        self.assertEqual((a.a, a.b), ('28013', '28014'))

    def test_ini_and_cli_precedence(self):
        self.write('[PiNE.LINK]\npine_slot=29011\nsecond_pine_slot=29012\nprotocol_dir=profiles\nscan_interval=0.8\n')
        a = self.load('--pine', '28011', '--scan-interval', '0.2')
        self.assertEqual((a.a, a.b, a.scan_interval), ('28011', '29012', .2))
        self.assertEqual(a.protocol_dir, self.path.parent / 'profiles')

    def test_lan_settings_and_local_override(self):
        self.write('[PiNE.LINK]\nmode=lan\n[PiNE.LAN]\nrole=join\npeer=192.168.1.10\nport=7788\nauto_connect=yes\n')
        a = self.load()
        self.assertIsNone(a.b)
        self.assertEqual((a.lan_settings.role, a.lan_settings.peer, a.lan_settings.port), ('join', '192.168.1.10', 7788))
        self.assertTrue(a.lan_settings.auto_connect)
        self.assertEqual(self.load('--local').b, '28012')
        self.assertEqual(self.load('--host').lan_settings.role, 'host')

    def test_invalid_inputs(self):
        for args in (('28011','028011'), ('--scan-interval','nan'), ('--seconds','0'),
                     ('--lan','--join',''), ('--lan','--port','0'), ('--lan','28011','28012'),
                     ('--config',str(self.path)), ('--local','--host')):
            self.invalid(*args)
        self.write('[PiNE.LINK]\nunknown=1\n')
        self.invalid()

    def test_lan_refuses_without_pine(self):
        with patch('pine_link.Pine') as pine, contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(['--lan', '--host']), 2)
            pine.assert_not_called()
        self.assertIn('not implemented', output.getvalue())

    def test_check_config_no_pine(self):
        with patch('pine_link.Pine') as pine, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['--check-config']), 0)
            pine.assert_not_called()
