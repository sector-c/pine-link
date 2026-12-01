"""Printer protocol qualification: original C1231LR status progression, no artwork writes."""
from pathlib import Path
import tempfile
import unittest

from adapters.reader.c1231lr import ACK, ENQ, NACK, C1231LR, frame


def packet(cmd, data=b''):
    body = bytes((len(data) + 6, cmd, 0, 0, 0)) + data + b'\x03'
    crc = 0
    for value in body:
        crc ^= value
    return b'\x02' + body + bytes((crc,))


class PrinterStatusTests(unittest.TestCase):
    def test_checked_font_upload_requires_no_card_and_does_not_print(self):
        with tempfile.TemporaryDirectory() as root:
            reader = C1231LR(root)
            bitmap = bytes(range(72))
            glyph = packet(0x7A, b'\x05' + bitmap)
            self.assertEqual(len(glyph), 81)
            self.assertEqual(reader.request(glyph), bytes((ACK,)))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x7A))
            self.assertEqual(reader.fonts[5], bitmap)
            self.assertEqual(reader.print_cycles, 0)
            bad = bytearray(glyph)
            bad[-1] ^= 0x01
            self.assertEqual(reader.request(bytes(bad)), bytes((NACK,)))
            self.assertEqual(reader.fonts[5], bitmap)
            reader.close()
            self.assertEqual(sorted(p.name for p in Path(root).iterdir()), ['card.bin'])

    def test_cleaning_is_waiting_for_card_not_illegal_command(self):
        with tempfile.TemporaryDirectory() as root:
            reader=C1231LR(root)
            self.assertEqual(reader.request(packet(0xA0)),bytes((ACK,)))
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0xA0,state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0xA0,state=0x34))
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0xA0,state=0x34))
            self.assertEqual(reader.position,0x30)
            self.assertTrue(reader.insert_cleaning_card())
            self.assertFalse(reader.insert_cleaning_card())
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0xA0,0x31,state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0xA0,0x32,state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0xA0,0x34,state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0xA0,0x30))
            self.assertFalse(reader.insert_cleaning_card())
            reader.close()
            self.assertEqual(sorted(p.name for p in Path(root).iterdir()), ['card.bin'])

    def test_wait_for_existing_card_and_read_on_second_enquiry(self):
        with tempfile.TemporaryDirectory() as root:
            directory=Path(root)
            saved=directory/'card.bin.1'
            payload=bytes(range(69))
            saved.write_bytes(payload)
            reader=C1231LR(directory)
            self.assertEqual(reader.request(packet(0x33,b'010')),bytes((ACK,)))
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0x33,state=0x34))
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0x33,state=0x34))
            self.assertFalse(reader.insert_existing_card('../card.bin'))
            self.assertFalse(reader.insert_existing_card('card.bin.1000'))
            self.assertTrue(reader.insert_existing_card('card.bin.1'))
            self.assertFalse(reader.insert_existing_card('card.bin.1'))
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0x33,0x31,state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))),
                             frame(0x33,0x31,data=payload))
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0x33,0x31))
            self.assertEqual(reader.request(packet(0x80)),bytes((ACK,)))
            for _ in range(5):reader.request(bytes((ENQ,)))
            reader.close()
            self.assertEqual(saved.read_bytes(),payload)
            self.assertEqual(sorted(p.name for p in directory.iterdir()),['card.bin','card.bin.1'])

    def test_card_insert_request_is_explicit_local_and_rejects_invalid_names(self):
        with tempfile.TemporaryDirectory() as root:
            directory=Path(root)
            (directory/'card.bin.2').write_bytes(b'K'*69)
            request_file=directory/'insert_card.request'
            reader=C1231LR(directory)
            reader.request(packet(0x33,b'010'))
            request_file.write_text('../card.bin.2')
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0x33,state=0x34))
            self.assertFalse(request_file.exists())
            self.assertEqual(reader.position,0x30)
            request_file.write_text('card.bin.2')
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0x33,0x31,state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))),
                             frame(0x33,0x31,data=b'K'*69))
            self.assertFalse(request_file.exists())
            reader.request(packet(0x80))
            for _ in range(5):reader.request(bytes((ENQ,)))
            reader.close()
            self.assertEqual((directory/'card.bin.2').read_bytes(),b'K'*69)

    def test_capture_mode_inserts_existing_card_without_disclosing_readback(self):
        with tempfile.TemporaryDirectory() as root:
            directory=Path(root)
            (directory/'card.bin.1').write_bytes(b'A'*69)
            reader=C1231LR(directory)
            self.assertEqual(reader.request(packet(0x33,b'200')),bytes((ACK,)))
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0x33,state=0x34))
            self.assertTrue(reader.insert_existing_card('card.bin.1'))
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0x33,0x31,state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0x33,0x31))
            reader.close()

    def test_explicit_cleaning_marker_advances_card_transport_without_card_file(self):
        with tempfile.TemporaryDirectory() as root:
            directory=Path(root)
            reader=C1231LR(directory)
            self.assertEqual(reader.request(packet(0xA0)),bytes((ACK,)))
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0xA0,state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0xA0,state=0x34))
            marker=directory/'cleaning_card.insert'
            marker.touch()
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0xA0,0x31,state=0x33))
            self.assertFalse(marker.exists())
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0xA0,0x32,state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0xA0,0x34,state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))),frame(0xA0,0x30))
            reader.close()
            self.assertEqual(sorted(p.name for p in directory.iterdir()),['card.bin'])

    def test_automatic_cleaning_repeats_without_insertion_marker(self):
        with tempfile.TemporaryDirectory() as root:
            directory=Path(root)
            reader=C1231LR(directory)
            for _ in range(2):
                self.assertEqual(reader.request(packet(0xA0)),bytes((ACK,)))
                self.assertEqual(reader.request(bytes((ENQ,))),frame(0xA0,state=0x33))
                self.assertEqual(reader.request(bytes((ENQ,))),frame(0xA0,state=0x34))
                self.assertEqual(reader.request(bytes((ENQ,))),frame(0xA0,0x31,state=0x33))
                self.assertFalse((directory/'cleaning_card.insert').exists())
                self.assertEqual(reader.request(bytes((ENQ,))),frame(0xA0,0x32,state=0x33))
                self.assertEqual(reader.request(bytes((ENQ,))),frame(0xA0,0x34,state=0x33))
                self.assertEqual(reader.request(bytes((ENQ,))),frame(0xA0,0x30))
            reader.close()
            self.assertEqual(sorted(p.name for p in directory.iterdir()),['card.bin'])

    def test_print_without_card_is_print_error_not_success(self):
        with tempfile.TemporaryDirectory() as root:
            reader = C1231LR(root)
            for cmd, args in ((0x7B, b''), (0x7C, b'010HELLO'), (0x7D, b'')):
                self.assertEqual(reader.request(packet(cmd, args)), bytes((ACK,)))
                self.assertEqual(reader.request(bytes((ENQ,))),
                                 frame(cmd, 0x30, error=0x35, state=0x33))
                self.assertEqual(reader.request(bytes((ENQ,))),
                                 frame(cmd, 0x30, error=0x35))
            self.assertEqual(reader.print_cycles, 0)

    def test_text_print_moves_thermal_to_read_write_then_completes(self):
        with tempfile.TemporaryDirectory() as root:
            reader = C1231LR(root)
            self.assertEqual(reader.request(packet(0xB0, b'1')), bytes((ACK,)))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0xB0, 0x31))
            self.assertEqual(reader.request(packet(0x7C, b'010HELLO')), bytes((ACK,)))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x7C, 0x32, state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x7C, 0x31, state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x7C, 0x31, state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x7C, 0x31))
            self.assertEqual(reader.print_cycles, 1)
            self.assertEqual(reader.request(packet(0x53, b'010'+b'A'*69)), bytes((ACK,)))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x53, 0x31))
            self.assertEqual(reader.request(packet(0x33, b'010')), bytes((ACK,)))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x33, 0x31, state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x33, 0x31, data=b'A'*69))
            reader.request(packet(0x80))
            for _ in range(5):
                reader.request(bytes((ENQ,)))
            self.assertEqual((Path(root)/'card.bin.1').read_bytes(), b'A'*69)
            self.assertFalse(list(Path(root).glob('*.png')))

    def test_cobra_ex_live_print_test_sequence_with_four_poll_cycles(self):
        # Sanitized replica of original live PRINT START command *order*,
        # not proprietary card bytes: B0 B0 78 53 7C 78 7C 80.
        with tempfile.TemporaryDirectory() as root:
            reader = C1231LR(root)
            bitmap = bytes([0x80] + [0] * 71)
            for cmd, args in ((0x10, b'1'), (0x7A, b'\x05' + bitmap),
                              (0xB0, b'1'), (0xB0, b'1'), (0x78, b'')):
                self.assertEqual(reader.request(packet(cmd, args)), bytes((ACK,)))
                self.assertEqual(reader.request(bytes((ENQ,)))[2], cmd)
                self.assertEqual(reader.error, 0x30)
            self.assertEqual(reader.position, 0x31)
            track = bytes(range(69))
            self.assertEqual(reader.request(packet(0x53, b'010' + track)), bytes((ACK,)))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x53, 0x31))
            for index, body in enumerate((b'001PRINT TEST', b'001MORE TEXT')):
                self.assertEqual(reader.request(packet(0x7C, body)), bytes((ACK,)))
                self.assertEqual([reader.request(bytes((ENQ,))) for _ in range(4)],
                                 [frame(0x7C, 0x32, state=0x33),
                                  frame(0x7C, 0x31, state=0x33),
                                  frame(0x7C, 0x31, state=0x33),
                                  frame(0x7C, 0x31)])
                self.assertEqual(reader.print_cycles, index + 1)
                if index == 0:
                    self.assertEqual(reader.request(packet(0x78)), bytes((ACK,)))
                    self.assertEqual(reader.request(bytes((ENQ,))), frame(0x78, 0x31))
            self.assertEqual(reader.request(packet(0x80)), bytes((ACK,)))
            for _ in range(5):
                reader.request(bytes((ENQ,)))
            reader.close()
            self.assertEqual((Path(root) / 'card.bin.1').read_bytes(), track)
            self.assertEqual(list(Path(root).glob('*.png')), [])

    def test_erase_motion_and_short_text_packet_error(self):
        with tempfile.TemporaryDirectory() as root:
            reader = C1231LR(root)
            reader.request(packet(0xB0, b'1'))
            self.assertEqual(reader.request(packet(0x7C, b'01')), bytes((ACK,)))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x7C, 0x31, error=0x41, state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x7C, 0x31, error=0x41))
            self.assertEqual(reader.request(packet(0x7D)), bytes((ACK,)))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x7D, 0x32, state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x7D, 0x31, state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x7D, 0x31, state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x7D, 0x31))
            self.assertEqual(reader.print_cycles, 1)

    def test_interrupted_print_does_not_claim_completion(self):
        with tempfile.TemporaryDirectory() as root:
            reader = C1231LR(root)
            reader.request(packet(0xB0, b'1'))
            reader.request(packet(0x7C, b'010PENDING'))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x7C, 0x32, state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x7C, 0x31, state=0x33))
            self.assertEqual(reader.print_cycles, 0)
            # Original controller can accept another command while printing;
            # there must be no false "completed" event for a cancelled job.
            reader.request(packet(0x40))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x40, 0x31))
            self.assertEqual(reader.print_cycles, 0)

    def test_barcode_without_card_is_illegal_request(self):
        with tempfile.TemporaryDirectory() as root:
            reader = C1231LR(root)
            self.assertEqual(reader.request(packet(0x7E)), bytes((ACK,)))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x7E, state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x7E, error=0x38, state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x7E, error=0x38, state=0x33))
            self.assertEqual(reader.request(bytes((ENQ,))), frame(0x7E, error=0x38))


if __name__ == '__main__':
    unittest.main()
