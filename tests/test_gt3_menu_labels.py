import unittest
from tools.verify_gt3_menu_labels import EXPECTED, count_labels, verify


class MenuLabelTests(unittest.TestCase):
    def test_literal_counts(self):
        image = b''.join((label.encode() + b'\0') * n for label, n in EXPECTED.items())
        self.assertEqual(count_labels(image), EXPECTED)

    def test_no_prefix_false_match(self):
        labels = count_labels(b'ar/select_car_2p\0ar/top_more\0')
        self.assertEqual(labels['ar/select_car_2p'], 1)
        self.assertEqual(labels['ar/select_car'], 0)
        self.assertEqual(labels['ar/top'], 0)

    def test_unknown_core_rejected(self):
        with self.assertRaisesRegex(ValueError, 'not the qualified original'):
            verify(b'ar/top\0ar/connect\0')
