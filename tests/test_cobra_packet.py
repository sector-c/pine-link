import unittest
from engines.cobra_packet import encode, decode, check_receipt


class CobraPacketTests(unittest.TestCase):
    def test_revision_and_length_boundaries(self):
        for header in (b'U1', b'J1'):
            for size in (7, 2045):
                data = header + bytes([255]) * (size - 2)
                wire = encode(data, header)
                self.assertEqual(wire[0], 0)
                self.assertEqual(len(wire), size + 2)
                self.assertEqual(wire[-1], (1 + sum(data)) % 256)
                self.assertEqual(decode(wire, header), wire[1:])
            for size in (6, 2046):
                with self.assertRaises(RuntimeError):
                    encode(header + bytes(size - 2), header)

    def test_corruption_and_wrong_revision(self):
        packet = encode(b'J1' + bytes(5), b'J1')
        for bad in (packet[:-1] + bytes([packet[-1] ^ 1]), b'\x01' + packet[1:], packet[:-2]):
            with self.assertRaises(RuntimeError):
                decode(bad, b'J1')
        with self.assertRaises(RuntimeError):
            decode(packet, b'U1')
        with self.assertRaises(RuntimeError):
            encode(b'J1' + bytes(5))
        with self.assertRaises(RuntimeError):
            encode(b'X1' + bytes(5), b'X1')

    def test_sequence_wrap_and_duplicate(self):
        for header in (b'U1', b'J1'):
            source = header + bytes([0, 0, 2, 37, 255])
            check_receipt({'expected':255}, {'expected':0,'ack':37}, source, header)
            check_receipt({'expected':0}, {'expected':0,'ack':37}, source, header)
            with self.assertRaises(RuntimeError):
                check_receipt({'expected':255}, {'expected':255,'ack':37}, source, header)
            with self.assertRaises(RuntimeError):
                check_receipt({'expected':255}, {'expected':0,'ack':36}, source, header)


if __name__ == '__main__':
    unittest.main()
