"""The shipped pine_link.ini has [PiNE.GT3]; the ports launcher must accept it."""
import tempfile
import unittest
from pathlib import Path

from pine_config import DEFAULT_CONFIG, parse_args


class Gt3SectionTests(unittest.TestCase):
    def test_shipped_ini_parses_for_ports_launcher(self):
        args = parse_args(['28011', '28012'], default_config=DEFAULT_CONFIG)
        self.assertEqual((args.a, args.b), ('28011', '28012'))

    def test_unknown_gt3_key_still_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            ini = Path(temp) / 'pine_link.ini'
            ini.write_text('[PiNE.GT3]\nenabled = false\nbogus = 1\n', encoding='utf-8')
            with self.assertRaises(SystemExit):
                parse_args(['--config', str(ini), '28011', '28012'])


if __name__ == '__main__':
    unittest.main()
