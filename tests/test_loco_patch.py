import tempfile
import unittest
from pathlib import Path
from emulator.patch_pcsx2x6_loco import build_changes, inspect, main

SAMPLE = '''#include "ACUART_GLUE.h"
// old handlers NM00001 NM00010
bool ACUART::SetupGameHandler(const std::string& S) {
    else 
        return false;
    s_device->Reset();
}
'''

class PatchTests(unittest.TestCase):
    def test_exact_marker_required(self):
        with self.assertRaises(ValueError): build_changes('foobar')
        with self.assertRaises(ValueError): build_changes(SAMPLE.replace('NM00001','NM12345'))
        self.assertIn('PINE_LOCO_COBRA_ENDPOINT', build_changes(SAMPLE))
        self.assertIn('std::make_unique<PiNELoCo::ExternalUART>', build_changes(SAMPLE))
        self.assertIn('s_device.reset()', build_changes(SAMPLE))
        self.assertRaises(ValueError, build_changes, build_changes(SAMPLE))
    def test_read_only_default_and_explicit_apply(self):
        with tempfile.TemporaryDirectory() as td:
            repo=Path(td); d=repo/'pcsx2/DEV9'; d.mkdir(parents=True)
            (d/'ACUART_GLUE.cpp').write_text(SAMPLE)
            self.assertEqual(main([str(repo)]),0)
            self.assertEqual((d/'ACUART_GLUE.cpp').read_text(),SAMPLE)
            with self.assertRaises(SystemExit):main([str(repo),'--apply'])
            self.assertEqual(main([str(repo),'--apply','--confirm-disposable-copy']),0)
            self.assertTrue((d/'ACUART_LOCO.h').exists())
            self.assertEqual((d/'ACUART_GLUE.cpp.pre-loco.bak').read_text(),SAMPLE)

if __name__=='__main__':unittest.main()
