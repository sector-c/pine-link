"""Older INIs may still carry the retired [PiNE.GT3] launcher section."""
import tempfile
import unittest
from pathlib import Path

from pine_config import DEFAULT_CONFIG, parse_args


class Gt3SectionTests(unittest.TestCase):
    def test_shipped_ini_parses_for_ports_launcher(self):
        args = parse_args(['28011', '28012'], default_config=DEFAULT_CONFIG)
        self.assertEqual((args.a, args.b), ('28011', '28012'))

    def test_shipped_ini_has_no_gt3_launcher_section(self):
        self.assertNotIn('[PiNE.GT3]', DEFAULT_CONFIG.read_text(encoding='utf-8'))

    def test_retired_gt3_section_is_ignored(self):
        with tempfile.TemporaryDirectory() as temp:
            ini = Path(temp) / 'pine_link.ini'
            ini.write_text('[PiNE.GT3]\nenabled = true\nadapter = legacy-paused\n', encoding='utf-8')
            args = parse_args(['--config', str(ini), '28011', '28012'])
            self.assertEqual((args.a, args.b), ('28011', '28012'))


if __name__ == '__main__':
    unittest.main()
