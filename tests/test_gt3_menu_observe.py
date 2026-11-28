import unittest
from unittest.mock import Mock
from research.gt3.menu_observe import sample_menu
from research.gt3.observe_stock import EXPECTED_IDENTITY


class SampleTests(unittest.TestCase):
    def setUp(self):
        self.peer = Mock(spec=['connection_snapshot', 'connection_is_pinned', 'info', 'block', 'words'])
        self.peer.connection_snapshot.return_value = (1, 10)
        self.peer.connection_is_pinned.return_value = True
        self.peer.info.return_value = (EXPECTED_IDENTITY, 0)
        self.peer.block.return_value = b'ar/top\0'.ljust(64, b'\0')
        self.peer.words.side_effect = [(0, 0, 1, 1), (0, 1, 0, 2, 3), (0, 0, 1, 1)]

    def test_stable_read_only(self):
        row = sample_menu(self.peer)
        self.assertTrue(row['consistent'])
        self.assertEqual(row['name'], 'ar/top')

    def test_changed_menu_is_inconsistent(self):
        self.peer.block.side_effect = [b'ar/top\0'.ljust(64, b'\0'), b'ar/connect\0'.ljust(64, b'\0')]
        self.assertFalse(sample_menu(self.peer)['consistent'])

    def test_reject_unpinned_or_wrong_revision_before_read(self):
        self.peer.connection_is_pinned.return_value = False
        with self.assertRaises(ValueError): sample_menu(self.peer)
        self.peer.connection_is_pinned.return_value = True
        self.peer.info.return_value = (('unknown', '', ''), 0)
        with self.assertRaises(ValueError): sample_menu(self.peer)
        self.peer.block.assert_not_called(); self.peer.words.assert_not_called()

    def test_lost_connection_rejected(self):
        self.peer.connection_snapshot.side_effect = [(1, 10), (2, 10)]
        with self.assertRaises(ValueError): sample_menu(self.peer)
