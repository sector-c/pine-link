import struct
import unittest
from research.gt3.permanent_gate_admission import BASE, audit, direct_references, word


class PermanentGateAdmissionTests(unittest.TestCase):
    def test_wrong_boot_rejected(self):
        with self.assertRaisesRegex(ValueError, 'boot digest'):
            audit(b'bad', b'bad')

    def test_word_bounds(self):
        data = struct.pack('<I', 7)
        self.assertEqual(word(data, BASE), 7)
        for address in (BASE-4, BASE+1, BASE+4):
            with self.assertRaises(ValueError):
                word(data, address)

    def test_zero_candidate_no_references(self):
        self.assertEqual(direct_references(bytes(32), BASE+16, BASE+32, scan_end=BASE+16),
                         {'direct_branch_sources': [], 'literal_pointer_sources': []})

    def test_branch_and_pointer_reference_detected(self):
        start = BASE+16
        jal = (3 << 26) | (start >> 2)
        branch = (4 << 26) | 2  # PC=BASE+4, target BASE+16
        data = struct.pack('<8I', jal, branch, start+4, 0, 0, 0, 0, 0)
        result = direct_references(data, start, BASE+32, scan_end=start)
        self.assertEqual(result['direct_branch_sources'], [hex(BASE), hex(BASE+4)])
        self.assertEqual(result['literal_pointer_sources'], [hex(BASE+8)])

    def test_backward_branch_detected(self):
        data = struct.pack('<8I', 0, 0, 0, 0, 0, 0, (4<<26)|0xfffd, 0)
        result = direct_references(data, BASE+16, BASE+20, scan_end=BASE+32)
        self.assertEqual(result['direct_branch_sources'], [hex(BASE+24)])

    def test_invalid_scan_bounds_rejected(self):
        for start,end,scan_end in ((BASE-4,BASE+4,BASE+4),(BASE+1,BASE+4,BASE+4),
                                   (BASE,BASE+8,BASE+4),(BASE,BASE+4,BASE+8)):
            with self.assertRaises(ValueError):
                direct_references(bytes(4),start,end,scan_end=scan_end)


if __name__ == '__main__':
    unittest.main()
