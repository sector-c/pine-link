"""Fail-closed, no-write tests for static T191 result candidate layout."""
import struct
import unittest
from unittest.mock import Mock
from research.gt3.result_observe import sample_result_candidate, RESULT_VTABLE, FIELDS
from research.gt3.hook_transaction import IDENTITY


def f(x):
    return struct.unpack('<I',struct.pack('<f',x))[0]


class ResultObserveTests(unittest.TestCase):
    def setUp(self):
        self.peer=Mock()
        self.peer.connection_snapshot.return_value=(1,999)
        self.peer.connection_is_pinned.return_value=True
        self.peer.info.return_value=(IDENTITY,0)
        self.words=(1, RESULT_VTABLE, 1, 1, f(22.), 1, f(20.), 1)
        self.peer.words.return_value=self.words

    def test_board_timer_is_not_end_event(self):
        value=sample_result_candidate(self.peer,0x1a00000)
        self.assertTrue(value.first_goal and value.board_done)
        self.assertFalse(value.end_event)
        self.assertEqual(value.class_name,'ResultLinkBattle')
        self.assertEqual(value.identity,IDENTITY)
        self.peer.block.assert_not_called()
        self.assertEqual(self.peer.words.call_count,2)
        expected=tuple(0x1a00000+offset for offset in FIELDS)
        self.peer.words.assert_called_with(expected)

    def test_wrong_vtable_or_stale_result_no_claim(self):
        self.peer.words.return_value=(1,0xdeadbeef,1,1,f(22),1,f(20),1)
        self.assertIsNone(sample_result_candidate(self.peer,0x1a00000))

    def test_object_changed_between_reads_no_claim(self):
        self.peer.words.side_effect=[self.words,(0,)+self.words[1:]]
        self.assertIsNone(sample_result_candidate(self.peer,0x1a00000))

    def test_board_not_finished_when_running_or_time_false(self):
        self.peer.words.return_value=(0, RESULT_VTABLE, 1, 0, f(4), 1, f(20), 1)
        self.assertFalse(sample_result_candidate(self.peer,0x1a00000).board_done)

    def test_float_nan_or_unpinned_rejected(self):
        self.peer.words.return_value=(1, RESULT_VTABLE, 1, 1, f(float('nan')),1,f(20),1)
        self.assertIsNone(sample_result_candidate(self.peer,0x1a00000))
        self.peer.connection_is_pinned.return_value=False
        with self.assertRaisesRegex(ValueError,'pinned'):
            sample_result_candidate(self.peer,0x1a00000)

    def test_wrong_revision_and_address_refused_before_read(self):
        with self.assertRaisesRegex(ValueError,'address'):
            sample_result_candidate(self.peer,0x1a00001)
        self.peer.info.return_value=(('not-gt3','crc','1.10'),0)
        with self.assertRaisesRegex(ValueError,'revision'):
            sample_result_candidate(self.peer,0x1a00000)
        self.peer.words.assert_not_called()


if __name__ == '__main__':
    unittest.main()
