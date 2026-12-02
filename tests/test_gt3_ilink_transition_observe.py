"""Read-only PINE candidate page timeline. Never writes to guest memory."""
import unittest
from unittest.mock import patch

from research.gt3.ilink_transition_observe import (
    ENTRY_WORDS, ObservationRejected, TransitionTimeline, read_transition_sample,
)
from research.gt3.ilink_entry_audit import ANCHORS
from research.gt3.observe_stock import EXPECTED_IDENTITY


class FakePeer:
    def __init__(self):
        self.epoch=(7,4812)
        self.status=(EXPECTED_IDENTITY,0)
        self.current=tuple(ANCHORS[a] for a in ENTRY_WORDS)
        self.writes=0

    def connection_snapshot(self): return self.epoch
    def connection_is_pinned(self,epoch): return epoch==self.epoch[0]
    def info(self): return self.status
    def words(self,addresses):
        if tuple(addresses)!=ENTRY_WORDS: raise AssertionError('unexpected read')
        return self.current
    def write_words(self,*_):
        self.writes+=1
        raise AssertionError('read-only probe must never write')


def menu(page, driver=0):
    return {'info':(EXPECTED_IDENTITY,0),'consistent':True,
            'name':page,'exited':0,'decided':0,'layout':1,'owner':1,
            'watches':(0,driver,0,0,0)}


class TransitionObservationTests(unittest.TestCase):
    def test_reads_original_code_and_page_without_writes(self):
        peer=FakePeer()
        with patch('research.gt3.ilink_transition_observe.sample_menu',
                   return_value=menu('ar/top')) as read:
            got=read_transition_sample(peer)
        read.assert_called_once_with(peer)
        self.assertEqual(got['candidate_page_name'],'ar/top')
        self.assertEqual(got['native_watches']['driver_pointer'],0)
        self.assertFalse(got['page_active_proven'])
        self.assertFalse(got['entrypoint_executed_proven'])
        self.assertFalse(got['safe_live_patch_proven'])
        self.assertEqual(peer.writes,0)

    def test_changed_original_entrypoint_fails_closed(self):
        peer=FakePeer()
        peer.current=(0,)+peer.current[1:]
        with self.assertRaisesRegex(ObservationRejected,'entrypoint code changed'):
            read_transition_sample(peer)
        self.assertEqual(peer.writes,0)

    def test_unpinned_or_unknown_game_fails_closed(self):
        peer=FakePeer()
        peer.epoch=None
        with self.assertRaises(ObservationRejected):
            read_transition_sample(peer)
        peer.epoch=(7,4812)
        peer.status=(('other','0000','1.0'),0)
        with self.assertRaisesRegex(ObservationRejected,'original USA'):
            read_transition_sample(peer)

    def test_candidate_page_record_must_be_consistent(self):
        peer=FakePeer()
        record=menu('ar/connect')
        record['consistent']=False
        with patch('research.gt3.ilink_transition_observe.sample_menu',return_value=record):
            with self.assertRaisesRegex(ObservationRejected,'changing candidate'):
                read_transition_sample(peer)

    def test_two_samples_before_candidate_transition_is_emitted(self):
        timeline=TransitionTimeline()
        record={'candidate_page_name':'ar/top','native_watches':{'driver_pointer':0}}
        self.assertEqual(timeline.update(record),[])
        events=timeline.update(record)
        self.assertEqual([e['kind'] for e in events],['stable_candidate_page'])
        self.assertIn('not proof',events[0]['interpretation'])
        record={'candidate_page_name':'ar/connect','native_watches':{'driver_pointer':0}}
        self.assertEqual(timeline.update(record),[])
        events=timeline.update(record)
        self.assertEqual(events[0]['name'],'ar/connect')
        self.assertTrue(events[0]['recognized_page'])
        self.assertEqual(timeline.update(record),[])

    def test_driver_pointer_change_is_reported_not_assumed_to_be_safe(self):
        timeline=TransitionTimeline()
        a={'candidate_page_name':'ar/top','native_watches':{'driver_pointer':0}}
        b={'candidate_page_name':'ar/top','native_watches':{'driver_pointer':0x110004}}
        timeline.update(a)
        changes=timeline.update(b)
        self.assertIn('driver_pointer_changed',[e['kind'] for e in changes])


if __name__=='__main__':
    unittest.main()
