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
from adapters.reader.print_render import render_job_png, WIDTH, HEIGHT, DEFAULT_GEOMETRY, _decode_png

ROOT = Path(__file__).resolve().parents[1]


def job(data, *, glyphs=None, offset=2):
    return {'schema':'cta-print-job-v2','passes':[{
        'mode':'0','bufferControl':'0','offset':offset,
        'data':list(data),'glyphs':glyphs or {}}]}


def filtered_png(width, height, pixel, rgba=False):
    """Stdlib PNG writer that cycles through all five row filters."""
    bpp = 4 if rgba else 3
    row = bytes(pixel) * width
    prior = bytes(len(row))
    raw = bytearray()
    for y in range(height):
        kind = y % 5
        out = bytearray()
        for i, v in enumerate(row):
            left = row[i - bpp] if i >= bpp else 0
            up = prior[i]
            upleft = prior[i - bpp] if i >= bpp else 0
            if kind == 0:
                pred = 0
            elif kind == 1:
                pred = left
            elif kind == 2:
                pred = up
            elif kind == 3:
                pred = (left + up) >> 1
            else:
                p = left + up - upleft
                pa, pb, pc = abs(p - left), abs(p - up), abs(p - upleft)
                pred = left if pa <= pb and pa <= pc else (up if pb <= pc else upleft)
            out.append((v - pred) & 255)
        raw += bytes((kind,)) + out
        prior = row
    def chunk(kind, body):
        return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))
    return (bytes.fromhex('89504e470d0a1a0a') +
            chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6 if rgba else 2, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(bytes(raw))) + chunk(b'IEND', b''))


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

    def _card_with_design(self, td, png_bytes=None):
        cards=Path(td)/'cards'
        CardInventory(cards)
        layouts=CardLayout(cards)
        layouts.designs.mkdir(exist_ok=True)
        (cards/'card.bin.1').write_bytes(b'A'*69)
        (layouts.designs/'blue.svg').write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="54" height="86">'
            '<rect width="54" height="86" fill="#2277bb"/></svg>')
        if png_bytes is not None:
            (layouts.designs/'blue.png').write_bytes(png_bytes)
        layouts.override('card.bin.1','blue.svg')
        return cards

    def test_prerendered_png_used_without_cairosvg_or_pillow(self):
        for rgba in (False, True):
            with tempfile.TemporaryDirectory() as td:
                pixel=(34,119,187,255) if rgba else (34,119,187)
                cards=self._card_with_design(td, filtered_png(WIDTH,HEIGHT,pixel,rgba))
                with patch.dict('sys.modules',{'cairosvg':None,'PIL':None}):
                    png=render_job_png(job(bytes((0x1b,0x67,5)),glyphs={'5':[255]*72}),
                                       cards=cards,card_name='card.bin.1')
                self.assertEqual(rgb_at(png,500,900)[0],(34,119,187))
                self.assertEqual(rgb_at(png,DEFAULT_GEOMETRY.origin_x+10,DEFAULT_GEOMETRY.origin_y+45)[0],(0,0,0))

    def test_prerendered_png_wins_even_when_svg_libraries_are_installed(self):
        # The PNG is the print artwork; the SVG renderer is never consulted.
        from types import ModuleType
        calls=[]
        fake=ModuleType('cairosvg')
        fake.svg2png=lambda **kw: calls.append(kw) or b''
        with tempfile.TemporaryDirectory() as td:
            cards=self._card_with_design(td, filtered_png(WIDTH,HEIGHT,(34,119,187)))
            with patch.dict('sys.modules',{'cairosvg':fake}):
                png=render_job_png({'schema':'cta-print-job-v2','passes':[]},
                                   cards=cards,card_name='card.bin.1')
        self.assertEqual(calls,[])
        self.assertEqual(rgb_at(png,500,900)[0],(34,119,187))

    def test_stale_stock_svg_from_older_version_still_prints_shared_art(self):
        # Unzipped over an older folder: cobra.ex/designs still holds the old
        # stock SVG with no PNG. The shared PNG must still be used.
        from shutil import copy2
        from adapters.reader.print_render import _background
        folder=ROOT/'reader'/'games'/'cobra'/'designs'
        svg=folder/'CR80_cobra_red.svg'
        if not svg.with_suffix('.png').exists():
            self.skipTest('bundled PNG artwork awaiting manual upload')
        with tempfile.TemporaryDirectory() as td:
            games=Path(td)/'games'
            shared=games/'cobra'/'designs'
            shared.mkdir(parents=True)
            copy2(svg,shared/svg.name)
            copy2(svg.with_suffix('.png'),shared/svg.with_suffix('.png').name)
            cards=games/'cobra.ex'/'cards'
            CardInventory(cards)
            layouts=CardLayout(cards)
            copy2(svg,layouts.designs/svg.name)  # leftover from the old layout
            (cards/'card.bin.1').write_bytes(b'A'*69)
            layouts.override('card.bin.1',svg.name)
            with patch.dict('sys.modules',{'cairosvg':None,'PIL':None}):
                actual=_background(cards,'card.bin.1')
        self.assertEqual(actual,_decode_png(svg.with_suffix('.png').read_bytes()))

    def test_wrong_size_prerendered_png_falls_back_to_white(self):
        with tempfile.TemporaryDirectory() as td:
            cards=self._card_with_design(td, filtered_png(10,10,(1,2,3)))
            with patch.dict('sys.modules',{'cairosvg':None}):
                png=render_job_png({'schema':'cta-print-job-v2','passes':[]},
                                   cards=cards,card_name='card.bin.1')
            self.assertEqual(rgb_at(png,500,900)[0],(255,255,255))

    def test_translucent_prerendered_png_composites_over_white(self):
        # RGBA artwork is flattened over white before captured printer dots.
        rgba = filtered_png(WIDTH, HEIGHT, (0, 100, 200, 128), rgba=True)
        rgb = _decode_png(rgba)
        self.assertEqual(tuple(rgb[:3]), (127, 177, 227))

    def test_corrupt_png_chunks_are_rejected_and_print_stays_available(self):
        valid = filtered_png(WIDTH, HEIGHT, (34,119,187))
        corrupt = bytearray(valid)
        corrupt[45] ^= 1                 # CRC mismatch in first IDAT chunk
        with self.assertRaisesRegex(ValueError, 'checksum'):
            _decode_png(bytes(corrupt))
        with self.assertRaises(ValueError):
            _decode_png(valid[:-6])      # Truncated end marker
        with tempfile.TemporaryDirectory() as td:
            cards = self._card_with_design(td, bytes(corrupt))
            with patch.dict('sys.modules', {'cairosvg': None, 'PIL': None}):
                png = render_job_png({'schema': 'cta-print-job-v2', 'passes': []},
                                     cards=cards, card_name='card.bin.1')
            self.assertEqual(rgb_at(png, 500, 900)[0], (255,255,255))

    def test_every_bundled_design_has_a_prerendered_png(self):
        svgs=sorted((ROOT/'reader/games/cobra/designs').glob('*.svg'))
        self.assertTrue(svgs)
        if not any(svg.with_suffix('.png').exists() for svg in svgs):
            self.skipTest('bundled PNG artwork awaiting manual upload')
        for svg in svgs:
            art=_decode_png(svg.with_suffix('.png').read_bytes())
            self.assertEqual(len(art),WIDTH*HEIGHT*3,svg.name)

    def test_bundled_design_fallback_matches_artwork_without_optional_libraries(self):
        # Exercise real EX/JP card artwork, not only a flat-color PNG fixture.
        # Both variants share three template designs and must be usable on a
        # fresh plain-Python Windows installation.
        from adapters.reader.print_render import _background
        if not any((ROOT/'reader/games/cobra/designs').glob('*.png')):
            self.skipTest('bundled PNG artwork awaiting manual upload')
        folder = ROOT / 'reader' / 'games' / 'cobra' / 'designs'
        for game in ('cobra.ex', 'cobra.jp'):
            for svg in sorted(folder.glob('CR80_*.svg')):
                with self.subTest(game=game, design=svg.name):
                    with tempfile.TemporaryDirectory() as td:
                        games = Path(td) / 'games'
                        target = games / 'cobra' / 'designs'
                        target.mkdir(parents=True)
                        from shutil import copy2
                        copy2(svg, target / svg.name)
                        copy2(svg.with_suffix('.png'), target / svg.with_suffix('.png').name)
                        cards = games / game / 'cards'
                        CardInventory(cards)
                        layouts = CardLayout(cards)
                        (cards / 'card.bin.1').write_bytes(b'A' * 69)
                        layouts.override('card.bin.1', svg.name)
                        with patch.dict('sys.modules', {'cairosvg': None, 'PIL': None}):
                            actual = _background(cards, 'card.bin.1')
                        expected = _decode_png(svg.with_suffix('.png').read_bytes())
                        self.assertEqual(actual, expected)
                        self.assertNotEqual(actual, bytearray(b'\xff\xff\xff' * (WIDTH * HEIGHT)))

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
