"""Static i.LINK selection/control-flow checks; synthetic original image only.

No proprietary image or native guest memory writes are needed in CI.
"""
import struct
import unittest

from research.gt3.ilink_entry_audit import (
    ANCHORS, EDGES, ORIGINAL_IMAGE_BASE, ORIGINAL_IMAGE_BYTES,
    EntryAuditRejected, audit_decoded_image, direct_jal_callers,
    jal_destination, word,
)


def fake_original_image():
    image = bytearray(ORIGINAL_IMAGE_BYTES)
    for address, value in ANCHORS.items():
        struct.pack_into('<I', image, address - ORIGINAL_IMAGE_BASE, value)
    for site, target in EDGES:
        instruction = 0x0C000000 | ((target >> 2) & 0x03FFFFFF)
        struct.pack_into('<I', image, site - ORIGINAL_IMAGE_BASE, instruction)
    name=b'i_link_battle\\x00'
    at=0x0030BD98 - ORIGINAL_IMAGE_BASE
    image[at:at+len(name)]=name
    return image


class ILinkTransitionAuditTests(unittest.TestCase):
    def test_original_normal_and_alternate_entry_paths(self):
        image = fake_original_image()
        report = audit_decoded_image(image, verify_digest=False)
        self.assertEqual(report['normal_ilink_dispatch'], '0x001152CC')
        self.assertEqual(report['common_connect_entry'], '0x001157D0')
        self.assertEqual(report['verified_direct_callers']['0x001157D0'],
                         ['0x00114AFC','0x00115090'])
        self.assertTrue(report['no_live_bootstrap_installation_authorized'])
        self.assertEqual(report['ilink_button_callback_slot'],'0x002927E4')
        self.assertEqual(report['ilink_button_callback_value_when_registered'],
                         '0x0010FB40')
        self.assertFalse(report['callback_runtime_copy_or_reload_verified'])

    def test_callback_slot_is_uninitialized_data_not_function_metadata(self):
        image = fake_original_image()
        # The original image has no callback ptr at this address. It is
        # filled by the game's 0x10FD18 initializer, not installed by PINE.
        self.assertEqual(word(image,0x002927E4),0)
        struct.pack_into('<I',image,0x002927E4-ORIGINAL_IMAGE_BASE,
                         0x0010FB40)
        with self.assertRaisesRegex(EntryAuditRejected,'static callback slot'):
            audit_decoded_image(image,verify_digest=False)

    def test_string_identity_of_original_i_link_selection_is_verified(self):
        image=fake_original_image()
        image[0x0030BD98-ORIGINAL_IMAGE_BASE]=0
        with self.assertRaisesRegex(EntryAuditRejected,'callback name'):
            audit_decoded_image(image,verify_digest=False)

    def test_original_core_digest_is_mandatory_for_default_audit(self):
        image = fake_original_image()
        with self.assertRaisesRegex(EntryAuditRejected,'SHA-256'):
            audit_decoded_image(image)
        with self.assertRaisesRegex(EntryAuditRejected,'size'):
            audit_decoded_image(image[:-4],verify_digest=False)

    def test_no_undocumented_jal_redirect_or_unknown_delay_slot(self):
        image = fake_original_image()
        address = 0x001152D0
        struct.pack_into('<I', image, address - ORIGINAL_IMAGE_BASE, 0)
        with self.assertRaisesRegex(EntryAuditRejected,'0x001152d0'):
            audit_decoded_image(image, verify_digest=False)
        with self.assertRaises(EntryAuditRejected):
            jal_destination(0x001152CC, 0)

    def test_second_connection_caller_must_not_be_ignored(self):
        image = fake_original_image()
        struct.pack_into('<I',image,0x00114AFC-ORIGINAL_IMAGE_BASE,0)
        with self.assertRaisesRegex(EntryAuditRejected,'0x00114afc'):
            audit_decoded_image(image,verify_digest=False)

    def test_duplicate_or_unrelated_caller_rejected(self):
        image = fake_original_image()
        site = 0x00123000
        struct.pack_into('<I',image,site-ORIGINAL_IMAGE_BASE,
                         0x0C000000 | (0x001157D0 >> 2))
        with self.assertRaisesRegex(EntryAuditRejected,'ambiguous original entry'):
            audit_decoded_image(image,verify_digest=False)

    def test_rejects_unaligned_and_out_of_bounds_code_reads(self):
        image = fake_original_image()
        for address in (ORIGINAL_IMAGE_BASE - 4,
                        ORIGINAL_IMAGE_BASE + 1,
                        ORIGINAL_IMAGE_BASE + ORIGINAL_IMAGE_BYTES + 1):
            with self.subTest(address=address),self.assertRaises(EntryAuditRejected):
                word(image,address)

    def test_single_normal_ilink_dispatch_is_not_whole_game_hook(self):
        image=fake_original_image()
        self.assertEqual(direct_jal_callers(image,0x00114FC0),(0x001152CC,))
        self.assertEqual(direct_jal_callers(image,0x001157D0),
                         (0x00114AFC,0x00115090))


if __name__ == '__main__':
    unittest.main()
