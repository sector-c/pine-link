"""Opt-in, card-paired printer capture regression; no real card artwork."""
import json
from pathlib import Path
import tempfile
import unittest

from adapters.reader.c1231lr import C1231LR, ACK, ENQ
from adapters.reader.print_jobs import PrintJobSink, paired_stem


def command(op, data=b''):
    body = bytes((len(data)+6, op, 0, 0, 0)) + data + b'\x03'
    crc = 0
    for byte in body:
        crc ^= byte
    return b'\x02' + body + bytes((crc,))


def finish_print(reader):
    for _ in range(4):
        reader.request(bytes((ENQ,)))


def eject(reader):
    reader.request(command(0x80))
    for _ in range(5):
        reader.request(bytes((ENQ,)))


class PrintJobCaptureTests(unittest.TestCase):
    def test_card_paired_source_preserves_queue_offset_and_glyphs(self):
        with tempfile.TemporaryDirectory() as temp:
            model = C1231LR(temp, print_capture=True)
            model.request(command(0x7A, b'\x05'+bytes(range(72))))
            model.request(command(0xB0, b'1'))
            # Queue a line but do not print.
            self.assertEqual(model.request(command(0x7C, b'10\x02FIRST')), bytes((ACK,)))
            finish_print(model)
            self.assertEqual(model.print_layers, [])
            # Append and print, triggering one snapshot of BOTH lines.
            self.assertEqual(model.request(command(0x7C, b'01\x03SECOND')), bytes((ACK,)))
            finish_print(model)
            model.request(command(0x53, b'010'+b'A'*69))
            eject(model)
            model.close()
            base = Path(temp)
            self.assertEqual((base/'card.bin.1').read_bytes(), b'A'*69)
            job = json.loads((base/'card.1.print.json').read_text())
            self.assertEqual(job['schema'], 'cta-print-job-v2')
            self.assertEqual([(p['mode'],p['bufferControl'],p['offset'],bytes(p['data']))
                              for p in job['passes']],
                             [('1','0',2,b'FIRST'),('0','1',3,b'SECOND')])
            for p in job['passes']:
                self.assertEqual(p['glyphs']['5'], list(range(72)))
            # PiNE.Print creates a complete plain-background PNG in the
            # same directory even when the cabinet has no SVG designs.
            png=(base/'card.1.png').read_bytes()
            self.assertTrue(png.startswith(bytes.fromhex('89504e470d0a1a0a')))
            self.assertEqual(png[16:24],bytes.fromhex('00000280000003f8'))
            self.assertFalse(list(base.glob('*.jpg')))

    def test_clear_replaces_waited_queue_and_erase_removes_printed_layers(self):
        with tempfile.TemporaryDirectory() as temp:
            model=C1231LR(temp, print_capture=True)
            model.request(command(0xB0, b'1'))
            model.request(command(0x7C, b'10\x02OLD')); finish_print(model)
            model.request(command(0x7C, b'00\x04NEW')); finish_print(model)
            self.assertEqual([bytes(x['data']) for x in model.print_layers],[b'NEW'])
            model.request(command(0x7D)); finish_print(model)
            self.assertEqual(model.print_layers, [])
            model.request(command(0x53, b'010'+b'B'*69))
            eject(model)
            model.close()
            self.assertEqual((Path(temp)/'card.bin.1').read_bytes(), b'B'*69)
            self.assertFalse((Path(temp)/'card.1.print.json').exists())

    def test_sequential_cards_do_not_share_stale_prints_or_fonts(self):
        with tempfile.TemporaryDirectory() as temp:
            model=C1231LR(temp, print_capture=True)
            for value, track in [(0xA5,b'C'),(0x5A,b'D')]:
                model.request(command(0x7A, bytes((8,)) + bytes((value,))*72))
                model.request(command(0xB0,b'1'))
                model.request(command(0x7C,b'00\x02CARD'))
                finish_print(model)
                model.request(command(0x53,b'010'+track*69))
                eject(model)
            model.close()
            base=Path(temp)
            one=json.loads((base/'card.1.print.json').read_text())
            two=json.loads((base/'card.2.print.json').read_text())
            self.assertEqual(one['passes'][0]['glyphs']['8'][0],0xA5)
            self.assertEqual(two['passes'][0]['glyphs']['8'][0],0x5A)
            self.assertEqual((base/'card.bin.1').read_bytes(),b'C'*69)
            self.assertEqual((base/'card.bin.2').read_bytes(),b'D'*69)
            self.assertTrue((base/'card.1.png').is_file())
            self.assertTrue((base/'card.2.png').is_file())

    def test_interrupted_print_does_not_export(self):
        with tempfile.TemporaryDirectory() as temp:
            model=C1231LR(temp,print_capture=True)
            model.request(command(0xB0,b'1'))
            model.request(command(0x7C,b'00\x02INTERRUPTED'))
            model.request(bytes((ENQ,)))
            model.request(command(0x40))
            model.request(command(0x53,b'010'+b'E'*69))
            eject(model);model.close()
            self.assertFalse((Path(temp)/'card.1.print.json').exists())

    def test_disabled_capture_never_writes_source(self):
        with tempfile.TemporaryDirectory() as temp:
            model=C1231LR(temp)
            model.request(command(0xB0,b'1'))
            model.request(command(0x7C,b'00\x02ONE'))
            finish_print(model)
            model.request(command(0x53,b'010'+b'F'*69))
            eject(model);model.close()
            self.assertEqual((Path(temp)/'card.bin.1').read_bytes(),b'F'*69)
            self.assertFalse((Path(temp)/'card.1.print.json').exists())

    def test_writer_failure_is_not_a_hardware_failure(self):
        class BrokenSink:
            def submit(self, card, passes):
                raise OSError('disconnected export volume')
            def close(self):
                raise OSError('disconnected export volume')
        with tempfile.TemporaryDirectory() as temp:
            model=C1231LR(temp,print_sink=BrokenSink())
            model.request(command(0xB0,b'1'))
            model.request(command(0x7C,b'00\x02PRINT'))
            finish_print(model)
            model.request(command(0x53,b'010'+b'G'*69))
            eject(model)
            model.close()
            self.assertEqual((Path(temp)/'card.bin.1').read_bytes(),b'G'*69)


    def test_existing_player_print_job_is_replaced_on_managed_reprint(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            old, new = b'R'*69, b'S'*69
            (base/'card.bin.1').write_bytes(old)
            (base/'card.1.print.json').write_text('{"previous":"print"}')
            model = C1231LR(temp, print_capture=True, selected_card='card.bin.1')
            model.request(command(0x33, b'010'))
            model.request(bytes((ENQ,)))
            model.request(bytes((ENQ,)))
            (base/'insert_card.request').write_text('card.bin.1',encoding='ascii')
            model.request(bytes((ENQ,)))
            model.request(bytes((ENQ,)))
            model.request(command(0x7C, b'00\x02NEW PLAYER CARD'))
            finish_print(model)
            model.request(command(0x53, b'010' + new))
            eject(model)
            model.close()
            self.assertEqual((base/'card.bin.1').read_bytes(), new)
            self.assertEqual((base/'card.bin.1.bak').read_bytes(), old)
            record=json.loads((base/'card.1.print.json').read_text())
            self.assertEqual(record['schema'],'cta-print-job-v2')
            self.assertEqual(bytes(record['passes'][0]['data']), b'NEW PLAYER CARD')
            self.assertTrue((base/'card.1.png').is_file())

    def test_paired_stems_are_sanitized(self):
        self.assertEqual(paired_stem('card.bin'),'card')
        self.assertEqual(paired_stem('card.bin.1'),'card.1')
        for name in ('../unsafe', 'card.bin.foo', 'print.bin', 'card.bin.-1'):
            with self.assertRaises(ValueError):
                paired_stem(name)


if __name__ == '__main__':
    unittest.main()
