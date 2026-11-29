import struct
import unittest
from unittest.mock import Mock, patch

from research.gt3 import result_observe as r
from hub.gt3_menu import IDENTITY


def floatword(x):
    return struct.unpack('<I', struct.pack('<f', x))[0]


class ResultTests(unittest.TestCase):
    def setUp(self):
        self.org, self.race = 0x600000, 0x700000
        self.result = self.race+r.RESULT_OFFSET
        self.peer = Mock()
        self.peer.connection_snapshot.return_value = (1, 9)
        self.peer.connection_is_pinned.return_value = True
        self.row = dict(info=(IDENTITY, 0), consistent=True, name='', layout=0,
                        watches=(1, 1, 10, 2, 3))
        self.words = dict(r.ANCHORS)
        self.words.update({r.ORGANIZATION:self.org, self.org+0x3c:self.race,
                           self.org+0x8c0:r.ORG_VTABLE, self.race:r.RACE_VTABLE,
                           self.race+4:self.org, self.race+0x34fb4:0,
                           self.race+r.ACTIVE_RESULT_OFFSET:self.result, r.ROLE_FLAG:0,
                           self.result+8:r.RESULT_VTABLE, self.result:0,
                           self.result+0x950:0, self.result+0x940:0,
                           self.result+0x918:0, self.result+0x94c:floatword(20.),
                           self.result+0x944:floatword(20.),
                           self.result+0x910:floatword(0.), self.result+0x91c:floatword(6.)})
        self.peer.words.side_effect = lambda addresses: tuple(self.words[a] for a in addresses)

    def probe(self):
        with patch.object(r, 'sample_menu', return_value=self.row):
            return r.sample_result_candidate(self.peer)

    def test_active_race_and_goal_and_board_never_authorize_completion(self):
        a = self.probe()
        self.assertFalse(a.first_goal or a.result_started or a.completed)
        self.words[self.result+0x950] = 1
        self.assertTrue(self.probe().first_goal)
        self.words[self.result] = 1
        self.words[self.result+0x918] = 1
        self.words[self.result+0x910] = floatword(7.)
        self.words[self.result+0x944] = floatword(-.1)
        self.words[self.result+0x94c] = floatword(-22.)
        b = self.probe()
        self.assertTrue(b.first_goal and b.result_started and b.board_animation_done)
        self.assertFalse(b.completed)
        self.assertTrue(b.membership_locked)

    def test_wrong_menu_or_view_rejected(self):
        self.row['name'] = 'ar/select_course'
        with self.assertRaises(ValueError): self.probe()
        self.peer.words.assert_not_called()
        self.row['name'] = ''
        self.words[self.race+0x34fb4] = 10
        with self.assertRaises(ValueError): self.probe()

    def test_view_is_not_role_and_registration_is_required(self):
        self.words[self.race+0x34fb4] = 1
        for role in (0, 1):
            self.words[r.ROLE_FLAG] = role
            candidate = self.probe()
            self.assertEqual((candidate.native_view, candidate.native_role_flag), (1, role))
            self.assertTrue(candidate.membership_locked)
            self.assertFalse(candidate.completed)
        self.words[r.ROLE_FLAG] = 0
        self.words[self.race+r.ACTIVE_RESULT_OFFSET] = 0
        with self.assertRaisesRegex(ValueError, 'embedded result not registered'):
            self.probe()

    def test_live_spectator_path_never_reads_unregistered_timers(self):
        self.words[r.ROLE_FLAG] = 1
        self.words[self.race+r.ACTIVE_RESULT_OFFSET] = 0
        for offset in (8, 0, 0x950, 0x940, 0x918, 0x94c, 0x944, 0x910, 0x91c):
            del self.words[self.result+offset]
        a = self.probe()
        self.assertIsInstance(a, r.SpectatorObservation)
        self.assertEqual((a.native_view, a.native_role_flag), (0, 1))
        self.assertTrue(a.membership_locked)
        self.assertFalse(a.completed)
        self.words[self.race+r.ACTIVE_RESULT_OFFSET] = self.result
        with self.assertRaisesRegex(ValueError, 'unexpected registered result'):
            self.probe()

    def test_torn_role_or_registration_rejected(self):
        a = r._read(self.peer)
        self.words[r.ROLE_FLAG] = 1
        self.words[self.race+r.ACTIVE_RESULT_OFFSET] = 0
        b = r._read(self.peer)
        with patch.object(r, '_read', side_effect=(a,b)):
            with self.assertRaisesRegex(ValueError, 'changed'):
                self.probe()

    def test_stale_pointer_wrong_vtable_and_nan_rejected(self):
        for key, wrong in ((r.ORGANIZATION,0), (self.race+4,0),
                           (self.result+8,0), (self.result+0x94c,floatword(float('nan')))):
            good = self.words[key]
            self.words[key] = wrong
            with self.assertRaises(ValueError): self.probe()
            self.words[key] = good

    def test_changed_anchor_and_connection_rejected(self):
        anchor = next(iter(r.ANCHORS))
        self.words[anchor] ^= 1
        with self.assertRaisesRegex(ValueError,'anchors'): self.probe()
        self.words[anchor] ^= 1
        self.peer.connection_snapshot.side_effect = [(1,9),(2,9)]
        with self.assertRaisesRegex(ValueError,'changed'): self.probe()

    def test_torn_flags_rejected(self):
        a = r._read(self.peer)
        self.words[self.result+0x950] = 1
        b = r._read(self.peer)
        with patch.object(r,'_read',side_effect=(a,b)):
            with self.assertRaisesRegex(ValueError,'changed'): self.probe()

    def test_native_timer_domains_and_field_specific_rejection(self):
        # Original update functions do not clamp these clocks at +/-120 s.
        self.words[self.result+0x94c] = floatword(-300.)
        self.words[self.result+0x944] = floatword(-400.)
        self.words[self.result+0x910] = floatword(200.)
        a = self.probe()
        self.assertEqual((a.wait_timer, a.end_timer, a.board_time), (-300., -400., 200.))
        self.assertFalse(a.completed)
        self.assertTrue(a.membership_locked)
        for offset, field, value in ((0x94c, 'wait_timer', 21.),
                                     (0x944, 'end_timer', float('inf')),
                                     (0x910, 'board_time', -1.),
                                     (0x91c, 'board_end_time', float('nan'))):
            with self.subTest(field=field):
                good = self.words[self.result+offset]
                self.words[self.result+offset] = floatword(value)
                with self.assertRaisesRegex(ValueError, f'{field}: raw=0x'):
                    self.probe()
                self.words[self.result+offset] = good

    def test_nonmatching_core_rejected(self):
        with self.assertRaisesRegex(ValueError,'digest'): r.verify_core(b'')


if __name__ == '__main__':
    unittest.main()
