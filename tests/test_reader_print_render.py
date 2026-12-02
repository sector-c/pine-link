"""PiNE.Print offline PNG exporter and original per-card file lifecycle tests."""
import json
from pathlib import Path
import struct
import tempfile
import unittest
import zlib
from unittest.mock import patch

from adapters.reader.card_inventory import CardInventory
from adapters.reader.card_layout import CardLayout
from adapters.reader.print_jobs import PrintJobSink
from adapters.reader.print_render import render_job_png, WIDTH, HEIGHT, DEFAULT_GEOMETRY


def job(data, *, glyphs=None, offset=2):
    return {'schema':'cta-print-job-v2','passes':[{
        'mode':'0','bufferControl':'0','offset':offset,
        'data':list(data),'glyphs':glyphs or {}}]}


def rgb_at(png, x, y):
    """Only the stdlib is used, also in the Windows runner."""
    if not png.startswith(bytes.fromhex('89504e470d0a1a0a')):
        raise ValueError('not a PNG')
    width,height=struct.unpack_from('>II',png,16)
    data=b''
    offset=8
    while offset<len(png):
        size=struct.unpack_from('>I',png,offset)[0]
        tag=png[offset+4:offset+8]
        chunk=png[offset+8:offset+8+size]
        if tag==b'IDAT':
            data+=chunk
        offset+=size+12
        if tag==b'IEND':
            break
    raw=zlib.decompress(data)
    stride=1+width*3
    assert raw[y*stride]==0
    start=y*stride+1+x*3
    return tuple(raw[start:start+3]),(width,height)


class PiNEPrintTests(unittest.TestCase):
    def test_white_fallback_with_no_templates_or_other_dependencies(self):
        with tempfile.TemporaryDirectory() as td:
            cards=Path(td)/'cards'
            CardInventory(cards)
            png=render_job_png(job(b'COBRA 123'),cards=cards,card_name='card.bin.1')
            self.assertEqual(rgb_at(png,500,900),( (255,255,255),(WIDTH,HEIGHT) ))
            self.assertEqual(rgb_at(png,5,105)[0],(255,255,255))
            self.assertIn(0,png)  # nonempty raster, all data encoded as PNG

    def test_actual_24x24_uploaded_glyph_becomes_bitmap_pixels(self):
        png=render_job_png(job(bytes((0x1b,0x67,5)),
                               glyphs={'5':[255]*72}))
        self.assertEqual(rgb_at(png,DEFAULT_GEOMETRY.origin_x+10,DEFAULT_GEOMETRY.origin_y+45)[0],(0,0,0))
        self.assertEqual(rgb_at(png,100,100)[0],(255,255,255))

    def test_truncated_or_invalid_original_controls_are_rejected(self):
        for payload in (b'\x1b',b'\x1bs',b'\x1bg',b'\x1bs05',b'\x00x',b'\x81'):
            with self.subTest(payload=payload),self.assertRaises(ValueError):
                render_job_png(job(payload))
        with self.assertRaises(ValueError):
            render_job_png({'schema':'wrong','passes':[]})

    def test_first_write_produces_json_and_png_beside_bin(self):
        with tempfile.TemporaryDirectory() as td:
            cards=Path(td)
            (cards/'card.bin.1').write_bytes(b'A'*69)
            writer=PrintJobSink(cards)
            self.assertTrue(writer.submit(cards/'card.bin.1',job(b'ALICE')['passes']))
            writer.close()
            self.assertEqual(writer.saved,1)
            self.assertEqual(writer.images_saved,1)
            self.assertEqual(writer.render_failures,0)
            self.assertTrue((cards/'card.1.print.json').is_file())
            self.assertEqual(rgb_at((cards/'card.1.png').read_bytes(),600,900)[0],
                             (255,255,255))
            self.assertEqual((cards/'card.bin.1').read_bytes(),b'A'*69)

    def test_returning_player_reprint_replaces_png_not_number(self):
        with tempfile.TemporaryDirectory() as td:
            cards=Path(td)
            (cards/'card.bin.1').write_bytes(b'A'*69)
            first=PrintJobSink(cards)
            first.submit(cards/'card.bin.1',job(b'ALICE')['passes'])
            first.close()
            old=(cards/'card.1.png').read_bytes()
            second=PrintJobSink(cards)
            second.submit(cards/'card.bin.1',job(b'BOB')['passes'],replace_existing=True)
            second.close()
            self.assertNotEqual((cards/'card.1.png').read_bytes(),old)
            self.assertFalse((cards/'card.2.png').exists())
            self.assertEqual(json.loads((cards/'card.1.print.json').read_text())
                             ['passes'][0]['data'],list(b'BOB'))

    def test_magnetic_only_rewrite_rerenders_previous_print_without_new_json(self):
        with tempfile.TemporaryDirectory() as td:
            cards=Path(td)
            (cards/'card.bin.1').write_bytes(b'A'*69)
            writer=PrintJobSink(cards)
            writer.submit(cards/'card.bin.1',job(b'OLD PRINT')['passes'])
            writer.close()
            before=(cards/'card.1.print.json').read_bytes()
            (cards/'card.1.png').unlink()
            after=PrintJobSink(cards)
            self.assertTrue(after.refresh(cards/'card.bin.1'))
            after.close()
            self.assertEqual((cards/'card.1.print.json').read_bytes(),before)
            self.assertTrue((cards/'card.1.png').is_file())
            self.assertEqual(after.saved,0)
            self.assertEqual(after.images_saved,1)

    def test_blank_card_without_print_source_gets_plain_png_not_fake_json(self):
        with tempfile.TemporaryDirectory() as td:
            cards=Path(td)
            (cards/'card.bin.1').write_bytes(b'A'*69)
            writer=PrintJobSink(cards)
            writer.refresh(cards/'card.bin.1')
            writer.close()
            self.assertFalse((cards/'card.1.print.json').exists())
            self.assertEqual(rgb_at((cards/'card.1.png').read_bytes(),100,200)[0],
                             (255,255,255))

    def test_bad_new_job_never_replaces_existing_good_png(self):
        with tempfile.TemporaryDirectory() as td:
            cards=Path(td)
            (cards/'card.bin.1').write_bytes(b'A'*69)
            writer=PrintJobSink(cards)
            writer.submit(cards/'card.bin.1',job(b'ALICE')['passes'])
            writer.close()
            original=(cards/'card.1.png').read_bytes()
            writer=PrintJobSink(cards)
            writer.submit(cards/'card.bin.1',job(b'\x1b')['passes'],replace_existing=True)
            writer.close()
            self.assertEqual(writer.render_failures,1)
            self.assertEqual((cards/'card.1.png').read_bytes(),original)
            self.assertEqual(json.loads((cards/'card.1.print.json').read_text())
                             ['passes'][0]['data'],[27])

    def test_svg_background_when_optional_libraries_installed(self):
        try:
            import cairosvg
            from PIL import Image
        except ImportError:
            self.skipTest('optional SVG backend is not installed')
        with tempfile.TemporaryDirectory() as td:
            cards=Path(td)/'cards'
            CardInventory(cards)
            layouts=CardLayout(cards)
            layouts.designs.mkdir(exist_ok=True)
            (cards/'card.bin.1').write_bytes(b'A'*69)
            (layouts.designs/'blue.svg').write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="54" height="86">'
                '<rect width="54" height="86" fill="#2277bb"/></svg>')
            layouts.override('card.bin.1','blue.svg')
            png=render_job_png(job(bytes((0x1b,0x67,5)),glyphs={'5':[255]*72}),
                               cards=cards,card_name='card.bin.1')
            self.assertEqual(rgb_at(png,500,900)[0],(34,119,187))
            self.assertEqual(rgb_at(png,DEFAULT_GEOMETRY.origin_x+10,DEFAULT_GEOMETRY.origin_y+45)[0],(0,0,0))

    def test_external_svg_reference_never_becomes_network_or_local_fetch(self):
        with tempfile.TemporaryDirectory() as td:
            cards=Path(td)/'cards'
            CardInventory(cards)
            layout=CardLayout(cards)
            layout.designs.mkdir(exist_ok=True)
            (cards/'card.bin.1').write_bytes(b'A'*69)
            (layout.designs/'bad.svg').write_text(
                '<svg xmlns="http://www.w3.org/2000/svg">'
                '<image href="file:///etc/passwd" /></svg>')
            layout.override('card.bin.1','bad.svg')
            png=render_job_png({'schema':'cta-print-job-v2','passes':[]},
                               cards=cards,card_name='card.bin.1')
            self.assertEqual(rgb_at(png,500,900)[0],(255,255,255))

    def test_unsafe_output_symlink_is_not_overwritten(self):
        if not hasattr(Path,'symlink_to'):
            self.skipTest('no symlink API')
        with tempfile.TemporaryDirectory() as td:
            cards=Path(td)/'cards'
            cards.mkdir()
            external=Path(td)/'outside.png'
            external.write_bytes(b'keep')
            try:
                (cards/'card.1.png').symlink_to(external)
            except (OSError,NotImplementedError):
                self.skipTest('symlink creation unavailable')
            writer=PrintJobSink(cards)
            writer.submit(cards/'card.bin.1',job(b'ABC')['passes'])
            writer.close()
            self.assertEqual(external.read_bytes(),b'keep')
            self.assertEqual(writer.images_saved,0)
            self.assertEqual(writer.render_failures,1)


if __name__=='__main__':
    unittest.main()
