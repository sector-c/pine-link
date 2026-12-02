"""Protocol parity with the DA09 native SIF relay."""
import unittest
from research.gt3.da09_reference import (
    request_shape_valid, callback_shape_valid, PFIS_FRAME_BYTES,
    PFIS_REPLY_BYTES, PFWE_CALLBACK_BYTES, PFWE_FIFO_LIMIT)
from engines.ee_rpc_relay import STATUS, RESET, MESSAGE


class Da09ReferenceContractTests(unittest.TestCase):
    def test_original_pfim_selector_shapes(self):
        self.assertTrue(request_shape_valid(0, 0, 8, 0))
        self.assertTrue(request_shape_valid(0, 0x40000000, 0, 0))
        self.assertTrue(request_shape_valid(0, 0x80000001, 0, 0))
        for args in ((0, 0, 0, 0), (0, 0x40000000, 8, 0),
                     (0, 0x80000000, 8, 0), (0, 0, 8, 992),
                     (2, 0, 8, 0), (0, -1, 0, 0)):
            with self.subTest(args=args):
                self.assertFalse(request_shape_valid(*args))

    def test_original_pfis_124_992_and_no_dummy_reply(self):
        self.assertEqual((PFIS_FRAME_BYTES, PFIS_REPLY_BYTES), (124, 992))
        self.assertTrue(request_shape_valid(1, 0x80000001, 124, 992))
        self.assertFalse(request_shape_valid(1, 0x80000001, 124, 0))
        self.assertFalse(request_shape_valid(1, 0x80000001, 0, 992))

    def test_original_pfwe_exact_callback_bytes(self):
        self.assertEqual(PFWE_CALLBACK_BYTES, {STATUS: 76, RESET: 0, MESSAGE: 12})
        self.assertEqual(PFWE_FIFO_LIMIT, 64)
        for sel, size in PFWE_CALLBACK_BYTES.items():
            self.assertTrue(callback_shape_valid(sel, bytes(size)))
            self.assertFalse(callback_shape_valid(sel, bytes(size+1)))
        self.assertFalse(callback_shape_valid(0xfffffffd, bytes(12)))


if __name__ == '__main__':
    unittest.main()
