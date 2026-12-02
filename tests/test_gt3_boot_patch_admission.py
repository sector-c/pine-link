"""Fail-closed checks for an optional, no-op PCSX2 boot-patch discovery probe."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from research.gt3 import boot_patch_admission as admission


class BootPatchAdmissionTests(unittest.TestCase):
    def test_only_same_word_can_be_emitted(self):
        with mock.patch.object(admission, 'decode', return_value=b'dummy'), \
             mock.patch.object(admission, 'audit', return_value={
                 'candidate_arcade_dispatch_jal':'0x001152cc'}), \
             mock.patch.object(admission, 'word', return_value=admission.ORIGINAL):
            result=admission.build_admission_probe('/unused')
        self.assertIn('patch=0,EE,001152CC,word,0C0453F0', result)
        self.assertEqual(result.count('patch='), 1)

    def test_reject_wrong_original_word(self):
        with mock.patch.object(admission,'decode',return_value=b'dummy'), \
             mock.patch.object(admission,'audit',return_value={
                 'candidate_arcade_dispatch_jal':'0x001152cc'}), \
             mock.patch.object(admission,'word',return_value=0x0):
            with self.assertRaisesRegex(ValueError, 'no longer matches'):
                admission.build_admission_probe('/unused')

    def test_refuses_to_overwrite_patch_file(self):
        with tempfile.TemporaryDirectory() as td, \
             mock.patch.object(admission,'build_admission_probe',return_value='no-op'):
            old=Path(td)/admission.NAME
            old.write_text('do not replace')
            self.assertEqual(admission.main(['unused','--out-dir',td]),2)
            self.assertEqual(old.read_text(),'do not replace')

    @unittest.skipUnless(os.getenv('GT3_ORIGINAL_CORE'),'private original CORE only')
    def test_private_original_image(self):
        content=admission.build_admission_probe(os.environ['GT3_ORIGINAL_CORE'])
        self.assertTrue(content.endswith('patch=0,EE,001152CC,word,0C0453F0\n'))


if __name__=='__main__':
    unittest.main()
