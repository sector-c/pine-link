"""Standalone magnetic card inventory migration/commit safety regression."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from adapters.reader.card_inventory import CardInventory, valid_saved_name


class CardInventoryTests(unittest.TestCase):
    def test_reserved_blank_and_numeric_order(self):
        with tempfile.TemporaryDirectory() as td:
            store=CardInventory(td)
            folder=Path(td)
            self.assertEqual((folder/'card.bin').read_bytes(), b'')
            (folder/'card.bin.10').write_bytes(b'J'*69)
            (folder/'card.bin.2').write_bytes(b'B'*69)
            (folder/'card.bin.1').write_bytes(b'A'*69)
            self.assertEqual(store.names(),('card.bin.1','card.bin.2','card.bin.10'))
            self.assertEqual(store.create(b'C'*69),'card.bin.3')
            self.assertEqual((folder/'card.bin').read_bytes(),b'')

    def test_legacy_migration_never_overwrites_numbered_card(self):
        for size in (69,138,207):
            with self.subTest(size=size), tempfile.TemporaryDirectory() as td:
                folder=Path(td)
                old=b'L'*size
                (folder/'card.bin').write_bytes(old)
                (folder/'card.bin.1').write_bytes(b'A'*69)
                store=CardInventory(td)
                self.assertEqual((folder/'card.bin.1').read_bytes(),b'A'*69)
                self.assertEqual((folder/'card.bin.2').read_bytes(),old)
                self.assertEqual((folder/'card.bin').read_bytes(),b'')
                CardInventory(td)
                self.assertEqual(store.names(),('card.bin.1','card.bin.2'))

    def test_fat_style_hardlink_failure_uses_exclusive_safe_copy(self):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            (folder/'card.bin').write_bytes(b'A'*69)
            with patch('adapters.reader.card_inventory.os.link',side_effect=OSError('not supported')):
                CardInventory(td)
            self.assertEqual((folder/'card.bin.1').read_bytes(),b'A'*69)
            self.assertEqual((folder/'card.bin').read_bytes(),b'')

    def test_stale_save_and_symlink_backup_refused(self):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            store=CardInventory(td)
            (folder/'card.bin.1').write_bytes(b'A'*69)
            (folder/'card.bin.1').write_bytes(b'B'*69)
            with self.assertRaises(RuntimeError):
                store.update('card.bin.1',b'A'*69,b'C'*69)
            self.assertEqual((folder/'card.bin.1').read_bytes(),b'B'*69)
            if hasattr(Path,'symlink_to'):
                backup=folder/'card.bin.1.bak'
                try:
                    backup.symlink_to(folder/'external')
                except (OSError, NotImplementedError):
                    pass
                else:
                    with self.assertRaises(ValueError):
                        store.update('card.bin.1',b'B'*69,b'C'*69)
                    self.assertEqual((folder/'card.bin.1').read_bytes(),b'B'*69)

    def test_size_and_name_guards(self):
        with tempfile.TemporaryDirectory() as td:
            store=CardInventory(td)
            for bad in ('card.bin','card.bin.0','card.bin.1000','card.bin.1.bak',
                        '../card.bin.1','card.bin.01',None):
                self.assertFalse(valid_saved_name(bad))
                with self.assertRaises(ValueError):
                    store.load(bad)
            for size in (0,1,68,70,208):
                with self.assertRaises(ValueError):
                    store.create(bytes(size))


if __name__ == '__main__':
    unittest.main()
