"""Shared per-game SVG designs and card overrides without changing UART."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from adapters.reader.c1231lr import C1231LR, ACK, ENQ
from adapters.reader.card_inventory import CardInventory
from adapters.reader.card_layout import CardLayout, LAYOUT_NAME, SCHEMA, valid_design_name
from hub.card_picker import CardPicker
from hub.reader_paths import reader_slot_dir


def request(op, data=b''):
    content = bytes((len(data) + 6, op, 0, 0, 0)) + data + b'\x03'
    parity = 0
    for v in content:
        parity ^= v
    return b'\x02' + content + bytes((parity,))


def eject(reader):
    assert reader.request(request(0x80)) == bytes((ACK,))
    for _ in range(5):
        reader.request(bytes((ENQ,)))


def new_track(reader, tag):
    assert reader.request(request(0xB0, b'1')) == bytes((ACK,))
    assert reader.request(request(0x53, b'010' + bytes((tag,))*69)) == bytes((ACK,))
    eject(reader)


def svg(pool, name):
    pool.mkdir(parents=True, exist_ok=True)
    (pool / name).write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding='utf-8')


class CardLayoutTests(unittest.TestCase):
    def test_new_card_draws_at_dispense_and_persists_only_after_commit(self):
        with tempfile.TemporaryDirectory() as td:
            picker = CardPicker(td, 'cobra.jp', 1)
            svg(picker.layouts.designs, 'blue.svg')
            svg(picker.layouts.designs, 'gold.svg')
            reader = C1231LR(picker.cards_directory,slot_directory=picker.directory, selected_card='blank')
            with patch('adapters.reader.card_layout.secrets.choice', return_value='gold.svg') as draw:
                reader.request(request(0xB0, b'1'))
                draw.assert_called_once()
                self.assertFalse((picker.cards_directory / LAYOUT_NAME).exists())
                # New files added AFTER B0 must not change dispensed stock.
                svg(picker.layouts.designs, 'later.svg')
                reader.request(request(0x53, b'010' + b'A'*69))
                eject(reader)
                reader.close()
            record = json.loads((picker.cards_directory / LAYOUT_NAME).read_text())
            self.assertEqual(record['schema'], SCHEMA)
            self.assertEqual(record['cards'], {
                'card.bin.1': {'design': 'gold.svg', 'source': 'random'}})
            self.assertEqual(reader.selected_card, 'card.bin.1')
            self.assertEqual((picker.cards_directory / 'card.bin.1').read_bytes(), b'A'*69)
            self.assertFalse((picker.cards_directory / 'card.1.png').exists())

    def test_ex_and_jp_share_stock_art_but_not_cards_or_layouts(self):
        with tempfile.TemporaryDirectory() as td:
            shared=Path(td)/'games/cobra/designs'
            svg(shared,'stock.svg')
            ex=CardPicker(td,'cobra.ex',1)
            jp=CardPicker(td,'cobra.jp',1)
            self.assertEqual(ex.design_pool(),('stock.svg',))
            self.assertEqual(jp.design_pool(),('stock.svg',))
            self.assertEqual(ex.layouts.design_path('stock.svg'),shared/'stock.svg')
            self.assertEqual(jp.layouts.design_path('stock.svg'),shared/'stock.svg')
            self.assertNotEqual(ex.layouts.path,jp.layouts.path)
            self.assertNotEqual(ex.cards_directory,jp.cards_directory)
            (ex.cards_directory/'card.bin.1').write_bytes(b'X'*69)
            ex.set_card_design('card.bin.1','stock.svg')
            self.assertIsNone(jp.layouts.assignment('card.bin.1'))

    def test_revision_specific_override_shadows_shared_artwork(self):
        with tempfile.TemporaryDirectory() as td:
            shared=Path(td)/'games/cobra/designs'
            svg(shared,'same.svg')
            svg(shared,'shared.svg')
            ex=CardPicker(td,'cobra.ex',1)
            jp=CardPicker(td,'cobra.jp',1)
            svg(ex.layouts.designs,'same.svg')
            (ex.layouts.designs/'same.svg').write_text(
                '<svg xmlns="http://www.w3.org/2000/svg"><rect width="1" height="1"/></svg>',
                encoding='utf-8')  # an edited design, not a copy of the shared one
            svg(ex.layouts.designs,'ex-only.svg')
            self.assertEqual(ex.design_pool(),('ex-only.svg','same.svg','shared.svg'))
            self.assertEqual(jp.design_pool(),('same.svg','shared.svg'))
            self.assertEqual(ex.layouts.design_path('same.svg'),ex.layouts.designs/'same.svg')
            self.assertEqual(jp.layouts.design_path('same.svg'),shared/'same.svg')
            self.assertIsNone(jp.layouts.design_path('ex-only.svg'))

    def test_stale_stock_copy_does_not_shadow_shared_artwork(self):
        # Older versions shipped the stock SVGs in cobra.ex/ and cobra.jp/
        # without PNGs. Unzipping a new version over an old folder leaves
        # those copies behind; they must not hide the shared SVG + PNG.
        with tempfile.TemporaryDirectory() as td:
            shared=Path(td)/'games/cobra/designs'
            svg(shared,'stock.svg')
            (shared/'stock.png').write_bytes(b'png')
            ex=CardPicker(td,'cobra.ex',1)
            svg(ex.layouts.designs,'stock.svg')
            self.assertEqual(ex.design_pool(),('stock.svg',))
            self.assertEqual(ex.layouts.design_path('stock.svg'),shared/'stock.svg')

    def test_shared_design_symlinks_and_invalid_files_are_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p=CardPicker(td,'cobra.jp',1)
            shared=Path(td)/'games/cobra/designs'
            shared.mkdir(parents=True)
            svg(shared,'safe.svg')
            self.assertEqual(p.design_pool(),('safe.svg',))
            link=shared/'linked.svg'
            try:
                link.symlink_to(shared/'safe.svg')
            except (OSError,NotImplementedError):
                self.skipTest('symlink unsupported')
            self.assertNotIn('linked.svg',p.design_pool())
            self.assertIsNone(p.layouts.design_path('linked.svg'))
            (shared/'safe.svg').unlink()
            (shared/'bad.png').write_bytes(b'not an SVG')
            self.assertEqual(p.design_pool(),())

    def test_non_cobra_layout_does_not_inherit_shared_cobra_art(self):
        with tempfile.TemporaryDirectory() as td:
            shared=Path(td)/'games/cobra/designs'
            svg(shared,'only-cobra.svg')
            cards=Path(td)/'games/other.title/cards'
            CardInventory(cards)
            layout=CardLayout(cards)
            self.assertEqual(layout.pool(),())
            self.assertIsNone(layout.design_path('only-cobra.svg'))

    def test_two_cabinets_share_design_pool_but_have_distinct_player_cards(self):
        with tempfile.TemporaryDirectory() as td:
            a = CardPicker(td, 'cobra.ex', 1)
            b = CardPicker(td, 'cobra.ex', 2)
            svg(a.layouts.designs, 'cabinet-a.svg')
            svg(b.layouts.designs, 'cabinet-b.svg')
            self.assertEqual(a.layouts.path, b.layouts.path)
            self.assertEqual(a.design_pool(), b.design_pool())
            for picker, key, design in ((a, 0x41, 'cabinet-a.svg'),
                                        (b, 0x42, 'cabinet-b.svg')):
                reader = C1231LR(picker.cards_directory,
                                 slot_directory=picker.directory, selected_card='blank')
                with patch('adapters.reader.card_layout.secrets.choice',
                           return_value=design):
                    new_track(reader, key)
                reader.close()
            self.assertEqual(a.design_for('card.bin.1')['design'], 'cabinet-a.svg')
            self.assertEqual(b.design_for('card.bin.2')['design'], 'cabinet-b.svg')
            self.assertEqual((a.cards_directory/'card.bin.1').read_bytes(), b'A'*69)
            self.assertEqual((b.cards_directory/'card.bin.2').read_bytes(), b'B'*69)

    def test_override_survives_player_rewrites_and_preserves_track_backup(self):
        with tempfile.TemporaryDirectory() as td:
            picker=CardPicker(td,'cobra.jp',1)
            svg(picker.layouts.designs,'one.svg')
            svg(picker.layouts.designs,'two.svg')
            new=C1231LR(picker.cards_directory,slot_directory=picker.directory,selected_card='blank')
            with patch('adapters.reader.card_layout.secrets.choice',return_value='one.svg'):
                new_track(new,0x41)
            new.close()
            before=(picker.cards_directory/'card.bin.1').read_bytes()
            self.assertEqual(picker.set_card_design('card.bin.1','two.svg'),
                             {'design':'two.svg','source':'override'})
            self.assertEqual((picker.cards_directory/'card.bin.1').read_bytes(),before)
            reread=C1231LR(picker.cards_directory,slot_directory=picker.directory,selected_card='card.bin.1')
            reread.request(request(0x33,b'010'))
            reread.request(bytes((ENQ,)))
            reread.request(bytes((ENQ,)))
            picker.insert('card.bin.1')
            reread.request(bytes((ENQ,)))
            reread.request(bytes((ENQ,)))
            reread.request(request(0x53,b'010'+b'B'*69))
            eject(reread)
            reread.close()
            self.assertEqual((picker.cards_directory/'card.bin.1').read_bytes(), b'B'*69)
            self.assertEqual((picker.cards_directory/'card.bin.1.bak').read_bytes(),before)
            self.assertFalse((picker.cards_directory/'card.bin.2').exists())
            self.assertEqual(picker.design_for('card.bin.1'),
                             {'design':'two.svg','source':'override'})
            self.assertFalse((picker.cards_directory/'card.1.png').exists())

    def test_manual_research_snapshot_inherits_existing_card_design(self):
        with tempfile.TemporaryDirectory() as td:
            picker=CardPicker(td,'cobra.ex',1)
            svg(picker.layouts.designs,'red.svg')
            r=C1231LR(picker.cards_directory,slot_directory=picker.directory,selected_card='blank')
            new_track(r,0x41)
            r.close()
            # Slot 2 has no persisted default: manual insertion stays append-only.
            original=C1231LR(picker.cards_directory,
                             slot_directory=reader_slot_dir(td,'cobra.ex',2))
            original.request(request(0x33,b'010'))
            self.assertTrue(original.insert_existing_card('card.bin.1'))
            original.request(bytes((ENQ,)))
            original.request(bytes((ENQ,)))
            original.request(request(0x53,b'010'+b'C'*69))
            eject(original)
            original.close()
            self.assertEqual(picker.design_for('card.bin.2'),
                             {'design':'red.svg','source':'inherited'})
            self.assertEqual((picker.cards_directory/'card.bin.1').read_bytes(),b'A'*69)
            self.assertEqual((picker.cards_directory/'card.bin.2').read_bytes(),b'C'*69)

    def test_no_design_pool_does_not_block_dispense_or_write(self):
        with tempfile.TemporaryDirectory() as td:
            picker=CardPicker(td,'cobra.jp',1)
            reader=C1231LR(picker.cards_directory,slot_directory=picker.directory,selected_card='blank')
            reader.request(request(0xB0,b'1'))
            self.assertFalse((picker.cards_directory / LAYOUT_NAME).exists())
            reader.request(request(0x53,b'010'+b'A'*69))
            eject(reader)
            reader.close()
            self.assertEqual(picker.inventory.load('card.bin.1'),b'A'*69)
            self.assertIsNone(picker.design_for('card.bin.1'))
            svg(picker.layouts.designs,'added.svg')
            later=C1231LR(picker.cards_directory,slot_directory=picker.directory,selected_card='blank')
            new_track(later,0x42)
            later.close()
            self.assertIsNone(picker.design_for('card.bin.1'))
            self.assertEqual(picker.design_for('card.bin.2')['design'],'added.svg')

    def test_cancelled_blank_dispense_has_no_card_or_persisted_layout(self):
        with tempfile.TemporaryDirectory() as td:
            picker=CardPicker(td,'cobra.jp',1)
            svg(picker.layouts.designs,'first.svg')
            r=C1231LR(picker.cards_directory,slot_directory=picker.directory,selected_card='blank')
            r.request(request(0xB0,b'1'))
            eject(r)
            r.close()
            self.assertFalse(list(picker.cards_directory.glob('card.bin.[0-9]*')))
            self.assertFalse((picker.cards_directory / LAYOUT_NAME).exists())

    def test_invalid_svg_names_symlinks_and_invalid_metadata_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            picker=CardPicker(td,'cobra.jp',1)
            svg(picker.layouts.designs,'valid.svg')
            svg(picker.layouts.designs,'wrong.png')
            for value in ('../evil.svg','/tmp/evil.svg','evil.svg/anything',
                          '.hidden.svg','invalid.txt',''):
                self.assertFalse(valid_design_name(value))
            with self.assertRaises(ValueError):
                picker.set_card_design('card.bin.1','../evil.svg')
            (picker.cards_directory/'card.bin.1').write_bytes(b'V'*69)
            with self.assertRaises(ValueError):
                picker.set_card_design('card.bin.1','wrong.png')
            self.assertEqual(picker.design_pool(),('valid.svg',))
            meta=picker.cards_directory / LAYOUT_NAME
            meta.write_text('not-json',encoding='utf-8')
            reader=C1231LR(picker.cards_directory,slot_directory=picker.directory,selected_card='blank')
            new_track(reader,0x42)
            reader.close()
            self.assertEqual(reader.layout_errors,1)
            self.assertEqual(meta.read_text(),'not-json')
            self.assertEqual((picker.cards_directory/'card.bin.2').read_bytes(),b'B'*69)
            meta.write_text(json.dumps({'schema':SCHEMA,'cards':{
                'card.bin.1':{'design':'valid.svg'}}}),encoding='utf-8')
            with self.assertRaises(ValueError):
                picker.design_for('card.bin.1')
            meta.unlink()
            self.assertEqual(picker.set_card_design('card.bin.1','valid.svg'),
                             {'design':'valid.svg','source':'override'})
            if hasattr(Path,'symlink_to'):
                link=picker.layouts.designs/'linked.svg'
                try:
                    link.symlink_to(picker.layouts.designs/'valid.svg')
                except (OSError,NotImplementedError):
                    pass
                else:
                    self.assertNotIn('linked.svg',picker.design_pool())

    def test_busy_layout_lock_cannot_stall_or_undo_card_save(self):
        with tempfile.TemporaryDirectory() as td:
            picker=CardPicker(td,'cobra.jp',1)
            svg(picker.layouts.designs,'stock.svg')
            lock=picker.cards_directory/(LAYOUT_NAME+'.lock')
            lock.write_text('other-writer')
            r=C1231LR(picker.cards_directory,slot_directory=picker.directory,selected_card='blank')
            new_track(r,0x44)
            r.close()
            self.assertEqual((picker.cards_directory/'card.bin.1').read_bytes(), b'D'*69)
            self.assertEqual(r.layout_errors,1)
            self.assertFalse((picker.cards_directory/LAYOUT_NAME).exists())
            self.assertEqual(lock.read_text(),'other-writer')
            lock.unlink()

    def test_removing_svg_during_physical_dispense_keeps_layout_identity(self):
        with tempfile.TemporaryDirectory() as td:
            picker=CardPicker(td,'cobra.jp',1)
            svg(picker.layouts.designs,'temporary.svg')
            r=C1231LR(picker.cards_directory,slot_directory=picker.directory,selected_card='blank')
            r.request(request(0xB0,b'1'))
            (picker.layouts.designs/'temporary.svg').unlink()
            r.request(request(0x53,b'010'+b'Q'*69))
            eject(r)
            r.close()
            self.assertEqual(picker.design_for('card.bin.1'),
                             {'design':'temporary.svg','source':'random'})
            self.assertEqual((picker.cards_directory/'card.bin.1').read_bytes(),b'Q'*69)

    def test_existing_assignment_is_never_downgraded_by_reader(self):
        with tempfile.TemporaryDirectory() as td:
            picker=CardPicker(td,'cobra.jp',1)
            svg(picker.layouts.designs,'a.svg')
            svg(picker.layouts.designs,'b.svg')
            (picker.cards_directory/'card.bin.1').write_bytes(b'A'*69)
            picker.set_card_design('card.bin.1','b.svg')
            self.assertEqual(picker.layouts.remember('card.bin.1','a.svg'),
                             {'design':'b.svg','source':'override'})
            self.assertEqual(picker.design_for('card.bin.1')['design'],'b.svg')


if __name__ == '__main__':
    unittest.main()
