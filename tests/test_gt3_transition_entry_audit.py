"""Tests for read-only original GT3 i.LINK entry analysis."""
import os
from pathlib import Path
import struct
import tempfile
import unittest

from research.gt3 import transition_entry_audit as audit


class TransitionEntryAuditTests(unittest.TestCase):
    def test_find_jal_exact_original_target(self):
        b = bytearray(16)
        struct.pack_into('<I', b, 0, audit.encode_jal(0x22d870))
        struct.pack_into('<I', b, 4, audit.encode_jal(0x22d9a8))
        self.assertEqual(audit.find_jal(b, 0x22d870), [audit.BASE])
        self.assertEqual(audit.find_jal(b, 0x22d9a8), [audit.BASE+4])

    def test_gp_ref_requires_gp_base_and_load_store(self):
        b = bytearray(20)
        for i, insn in enumerate((0xaf82b2e8, 0xaf80b2e8, 0x8f82b2e8,
                                  0xaf62b2e8, 0x2402b2e8)):
            struct.pack_into('<I', b, i*4, insn)
        refs = audit.gp_refs(b, audit.LINK_ENABLED)
        self.assertEqual([r['address'] for r in refs],
                         [f'0x{audit.BASE+i*4:08x}' for i in range(3)])
        self.assertEqual([r['operation'] for r in refs], ['sw','sw','lw'])

    def test_unknown_image_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'fake.CORE.GT3'
            path.write_bytes(b'not the original GT3 core')
            with self.assertRaisesRegex(ValueError, 'unsupported CORE'):
                audit.decode(path)
        with self.assertRaisesRegex(ValueError, 'unsupported EE image'):
            audit.audit(bytes(audit.IMAGE_SIZE))

    def test_out_of_range_addresses_rejected(self):
        with self.assertRaises(ValueError):
            audit.word(b'\0'*16, audit.BASE+17)
        with self.assertRaises(ValueError):
            audit.encode_jal(0x22d871)

    @unittest.skipUnless(os.environ.get('GT3_ORIGINAL_CORE'),
                         'only run against a privately supplied USA v1.10 CORE.GT3')
    def test_real_original_code_flow(self):
        report=audit.audit(audit.decode(os.environ['GT3_ORIGINAL_CORE']))
        self.assertEqual(report['candidate_arcade_dispatch_jal'],'0x001152cc')
        self.assertEqual(report['native_session_enable_call'],'0x0022d904')
        self.assertEqual(report['arcade_connect_page_entry'],'0x001157d0')
        self.assertTrue(report['late_race_start_not_bootstrap_candidate'])
        self.assertFalse(report['safe_to_install_adapter'])
        self.assertFalse(report['menu_transition_verified_live'])


if __name__ == '__main__':
    unittest.main()
