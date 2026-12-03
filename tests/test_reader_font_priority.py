"""The 3-tier font hierarchy, portable BIZ fallback and outlined art tests."""
# SPDX-License-Identifier: GPL-3.0-only
import hashlib
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from adapters.reader.card_inventory import CardInventory
from adapters.reader.card_layout import CardLayout
from adapters.reader import sanwa_fonts
from adapters.reader.print_jobs import PrintJobSink
from adapters.reader.print_render import render_job_png, _safe_svg

ROOT = Path(__file__).resolve().parents[1]
FONT_DIR = ROOT/'adapters/reader/fonts'
CAPTURE = {'schema':'cta-print-job-v2', 'passes':[{
    'mode':'0', 'bufferControl':'0', 'offset':1,
    'printConditionsRaw':[0x37,0x30,0x30,0x30,0x30,0x30],
    'data':list('アリエス　日本語\rA1'.encode('shift_jis')),
    'glyphs':{},
}]}
LATIN = {'schema':'cta-print-job-v2', 'passes':[{
    'mode':'0', 'bufferControl':'0', 'offset':1,
    'data':list(b'ABC123\rabc'), 'glyphs':{},
}]}
ART = ('CR80_cobra_red.svg', 'CR80_lady_blue.svg', 'CR80_crystalboy_gold.svg')


def add_synthetic_originals(directory):
    """Recreate only verified regions from the distributed font pack.

    These are NOT firmware files and must never be distributed as such. Their
    purpose is to prove precedence without adding full Sanwa ROMs to tests.
    """
    flash=sanwa_fonts.load_font(FONT_DIR/'crp-1231br-fonts.bin')
    resident=sanwa_fonts.load_resident(FONT_DIR/'crp-1231br-fonts.bin')
    (directory/'MBM29F800BA.BIN').write_bytes(flash._flash)
    raw=bytearray(131072)
    start,end=sanwa_fonts.BR_START,sanwa_fonts.BR_END
    logical=resident._data
    raw[start:end:2]=logical[1::2]
    raw[start+1:end:2]=logical[::2]
    (directory/'crp-1231br-10_ver01.07.epr').write_bytes(raw)


class FontSourcePriorityTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.d=Path(self.temporary.name)
        shutil.copy2(FONT_DIR/'crp-1231br-fonts.bin',self.d/'crp-1231br-fonts.bin')
        shutil.copy2(FONT_DIR/'BIZUDGothic-SJIS.raster',self.d/'BIZUDGothic-SJIS.raster')

    def test_auto_prefers_each_original_dump_to_font_pack(self):
        packed_flash=sanwa_fonts.load_font(fonts_dir=self.d)
        packed_resident=sanwa_fonts.load_resident(fonts_dir=self.d)
        self.assertTrue(packed_flash.jis_verified_source)
        self.assertIsNotNone(packed_resident)
        add_synthetic_originals(self.d)
        raw_flash=sanwa_fonts.load_font(fonts_dir=self.d)
        raw_resident=sanwa_fonts.load_resident(fonts_dir=self.d)
        self.assertIsInstance(raw_flash,sanwa_fonts.SanwaFlash)
        self.assertFalse(raw_flash.jis_verified_source)  # synthetic, not authentic ROM
        self.assertEqual(raw_flash.valid_banks,frozenset(('narrow','wide')))
        self.assertIsInstance(raw_resident,sanwa_fonts.SanwaResident)
        self.assertIsNot(raw_flash,packed_flash)
        self.assertIsNot(raw_resident,packed_resident)
        self.assertEqual(raw_flash.glyph('A'),packed_flash.glyph('A'))
        self.assertEqual(raw_resident.glyph('ｱ'),packed_resident.glyph('ｱ'))
        self.assertEqual(render_job_png(LATIN,fonts_dir=self.d,font_source='auto'),
                         render_job_png(LATIN,fonts_dir=self.d,font_source='pack'))

    def test_partial_original_banks_use_pack_for_missing_bank(self):
        add_synthetic_originals(self.d)
        (self.d/'crp-1231br-10_ver01.07.epr').unlink()
        self.assertFalse(sanwa_fonts.load_font(fonts_dir=self.d).jis_verified_source)
        self.assertIs(sanwa_fonts.load_resident(fonts_dir=self.d),
                      sanwa_fonts.load_resident(preference='pack',fonts_dir=self.d))
        (self.d/'MBM29F800BA.BIN').unlink()
        self.assertIs(sanwa_fonts.load_font(fonts_dir=self.d),
                      sanwa_fonts.load_font(preference='pack',fonts_dir=self.d))

    def test_override_hardware_pack_fallback_and_corrupt_file(self):
        add_synthetic_originals(self.d)
        self.assertIs(sanwa_fonts.load_font(fonts_dir=self.d,preference='pack'),
                      sanwa_fonts.load_font(self.d/'crp-1231br-fonts.bin'))
        self.assertIsNone(sanwa_fonts.load_font(preference='fallback',fonts_dir=self.d))
        self.assertIsNone(sanwa_fonts.load_resident(preference='fallback',fonts_dir=self.d))
        self.assertIsNone(sanwa_fonts.load_font(self.d/'MBM29F800BA.BIN',preference='fallback'))
        self.assertIsNotNone(sanwa_fonts.load_font(preference='hardware',fonts_dir=self.d))
        (self.d/'MBM29F800BA.BIN').write_bytes(b'invalid hardware dump')
        self.assertIs(sanwa_fonts.load_font(fonts_dir=self.d),
                      sanwa_fonts.load_font(preference='pack',fonts_dir=self.d))
        self.assertIsNone(sanwa_fonts.load_font(preference='hardware',fonts_dir=self.d))
        with self.assertRaises(ValueError):
            render_job_png(LATIN,font_source='unsupported',fonts_dir=self.d)

    def test_rebuilt_override_is_rejected(self):
        # Old alias is no longer a public selection. Only pack mode and the canonical hardware-specific filename are supported.
        self.assertEqual(sanwa_fonts.FONT_SOURCES, ('auto', 'hardware', 'pack', 'fallback'))
        with self.assertRaises(ValueError):
            sanwa_fonts.load_font(preference='rebuilt', fonts_dir=self.d)
        with self.assertRaises(ValueError):
            sanwa_fonts.load_resident(preference='rebuilt', fonts_dir=self.d)
        with self.assertRaises(ValueError):
            render_job_png(CAPTURE, font_source='rebuilt', fonts_dir=self.d)
        cards=self.d/'invalid-cards'
        cards.mkdir()
        with self.assertRaises(ValueError):
            PrintJobSink(cards, font_source='rebuilt')
        with patch.dict(os.environ, {'PINE_PRINT_FONT_SOURCE':'rebuilt'}):
            with self.assertRaises(ValueError):
                PrintJobSink(cards)
        for module, arguments in [
            ('adapters.reader.c1231lr', [str(self.d/'reject.sock'), str(cards)]),
            ('tools.replay_sanwa_print', []),
        ]:
            with self.subTest(command=module):
                proc=subprocess.run([sys.executable,'-m',module,*arguments,
                                     '--font-source','rebuilt'], cwd=ROOT,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    timeout=10)
                self.assertEqual(proc.returncode, 2, proc.stderr.decode(errors='replace'))
                self.assertIn(b'invalid choice', proc.stderr)

    def test_canonical_pack_is_shipped(self):
        self.assertTrue((FONT_DIR / 'crp-1231br-fonts.bin').exists())
        self.assertEqual(sanwa_fonts.PACK_FILE, 'crp-1231br-fonts.bin')
        self.assertFalse((FONT_DIR / ('sanwa' + '-fonts.bin')).exists())
        self.assertFalse((FONT_DIR / 'rebuilt-fonts.bin').exists())

    def test_fallback_when_packed_and_originals_missing(self):
        expected=render_job_png(CAPTURE,font_source='fallback',fonts_dir=self.d)
        (self.d/'crp-1231br-fonts.bin').unlink()
        self.assertIsNone(sanwa_fonts.load_font(fonts_dir=self.d))
        self.assertIsNone(sanwa_fonts.load_resident(fonts_dir=self.d))
        self.assertEqual(render_job_png(CAPTURE,fonts_dir=self.d),expected)
        self.assertNotEqual(render_job_png(CAPTURE,font_source='pack',fonts_dir=FONT_DIR),expected)
        # Works without Pillow: packaged bitmaps are decoded by stdlib only.
        with patch.dict('sys.modules', {'PIL':None,'PIL.Image':None,'PIL.ImageDraw':None,'PIL.ImageFont':None}):
            self.assertEqual(render_job_png(CAPTURE,fonts_dir=self.d),expected)

    def test_biz_cache_works_without_ttf_and_preserves_provenance(self):
        # The distributed reader intentionally contains no TTF. Its raster
        # cache still renders Japanese and Latin glyphs with no Pillow.
        self.assertFalse((FONT_DIR/'BIZUDGothic-Regular.ttf').exists())
        self.assertFalse((self.d/'BIZUDGothic-Regular.ttf').exists())
        atlas=sanwa_fonts.load_fallback(fonts_dir=self.d)
        self.assertIsInstance(atlas,sanwa_fonts._BIZAtlas)
        self.assertEqual(sanwa_fonts.FALLBACK_TTF_SHA256,
                         'e267830408f04daf92858d89477f2df8539c05ee4fe597d13ffdcaa7565b519e')
        readme=(FONT_DIR/'README.md').read_text(encoding='utf-8')
        self.assertIn(sanwa_fonts.FALLBACK_TTF_SHA256,readme)
        self.assertIn('https://github.com/googlefonts/',readme)
        for char,wide in [('ソ',True),('ラ',True),('ア',True),('日',True),('あ',True),
                          ('A',False),('ｱ',False)]:
            with self.subTest(ch=char):
                glyph=atlas.glyph(char,fullwidth=wide)
                self.assertIsNotNone(glyph)
                self.assertTrue(any(any(row) for row in glyph))
        with patch.dict('sys.modules', {'PIL':None,'PIL.Image':None,
                                        'PIL.ImageDraw':None,'PIL.ImageFont':None}):
            self.assertIsInstance(sanwa_fonts.load_fallback(fonts_dir=self.d),
                                  sanwa_fonts._BIZAtlas)
        (self.d/'BIZUDGothic-SJIS.raster').write_bytes(b'broken')
        self.assertIsNone(sanwa_fonts.load_fallback(fonts_dir=self.d))

    def test_sink_accepts_env_config_and_explicit_override(self):
        cards=self.d/'cards'
        cards.mkdir()
        with patch.dict(os.environ, {'PINE_PRINT_FONT_SOURCE':'fallback'}):
            sink=PrintJobSink(cards)
            self.assertEqual(sink.font_source,'fallback')
            sink.close()
        sink=PrintJobSink(cards,font_source='pack')
        self.assertEqual(sink.font_source,'pack')
        sink.close()
        with self.assertRaises(ValueError):
            PrintJobSink(cards,font_source='invalid')

    @unittest.skipUnless(hasattr(socket, 'AF_UNIX'), 'requires Unix-domain sockets')
    def test_real_reader_launches_with_canonical_pack_override(self):
        # Regression for the reader service forwarding --font-source to serve().
        path=self.d/'reader.sock'
        proc=subprocess.Popen([sys.executable, '-m', 'adapters.reader.c1231lr',
                               str(path), str(self.d/'reader-cards'),
                               '--font-source', 'pack'], cwd=ROOT,
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            for _ in range(100):
                if path.exists():
                    break
                if proc.poll() is not None:
                    self.fail('reader exited early: '+proc.stderr.read().decode(errors='replace'))
                time.sleep(0.02)
            self.assertTrue(path.exists())
            with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
                client.settimeout(2)
                client.connect(str(path))
            self.assertEqual(proc.wait(timeout=5),0)
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=5)
            proc.stderr.close()

    def test_outlined_svgs_are_shared_across_ex_and_jp(self):
        source=ROOT/'reader/games/cobra/designs'
        for name in ART:
            data=(source/name).read_bytes()
            self.assertNotIn(b'<text',data)
            _safe_svg(data)
            for game in ('cobra.ex','cobra.jp'):
                self.assertFalse((ROOT/'reader/games'/game/'designs'/name).exists())
        # The renderer can resolve one shared file for both revisions; only
        # card inventory and saved layout metadata stay separate.
        for game in ('cobra.ex','cobra.jp'):
            with tempfile.TemporaryDirectory() as d:
                local=Path(d)/'games'
                designs=local/'cobra/designs'
                designs.mkdir(parents=True)
                shutil.copy2(source/ART[0],designs/ART[0])
                src_png=(source/ART[0]).with_suffix('.png')
                if src_png.is_file():
                    shutil.copy2(src_png,designs/src_png.name)
                cards=local/game/'cards'
                CardInventory(cards)
                layouts=CardLayout(cards)
                (cards/'card.bin.1').write_bytes(b'A'*69)
                layouts.override('card.bin.1',ART[0])
                preview=render_job_png({'schema':'cta-print-job-v2','passes':[]},
                                       cards=cards,card_name='card.bin.1')
                blank=render_job_png({'schema':'cta-print-job-v2','passes':[]})
                if not src_png.is_file():
                    try:
                        import cairosvg
                        from PIL import Image
                    except ImportError:
                        self.skipTest('no optional SVG renderer and bundled PNG pending upload')
                self.assertNotEqual(preview,blank)


if __name__=='__main__':
    unittest.main()
