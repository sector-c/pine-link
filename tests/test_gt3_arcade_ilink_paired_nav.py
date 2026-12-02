import unittest
from research.gt3.arcade_ilink_visual_guard import ArcadeSelection, AmbiguousArcadeFrame
from research.gt3.arcade_ilink_paired_nav import (
    PairedNavigationRejected, next_pair_actions, navigate_pair_to_ilink)


def obs(i):
    return ArcadeSelection(i, tuple([100 if j != i else 1000 for j in range(7)]), 5000)


class PairedNavTests(unittest.TestCase):
    def test_interleaves_both_guests_without_cross(self):
        rows=[0,4]
        events=[]
        def observe(i):return obs(rows[i])
        def press(i,key):
            events.append((i,key))
            self.assertEqual(key,'Down')
            rows[i]+=1
        r=navigate_pair_to_ilink(observe,press,sleep=lambda:None)
        self.assertEqual(r['selected_rows'],(6,6))
        self.assertEqual([i for i,key in events[:4]],[0,1,0,1])
        self.assertEqual([i for i,key in events].count(0),6)
        self.assertEqual([i for i,key in events].count(1),2)
        self.assertTrue(r['ready_for_operator_verified_cross'])
        self.assertFalse(any(key in ('K','Cross','Return') for _,key in events))

    def test_no_input_if_any_screen_untrusted(self):
        events=[]
        with self.assertRaises(PairedNavigationRejected):
            navigate_pair_to_ilink(lambda i: obs(3) if i==0 else None,
                                   lambda *args: events.append(args),sleep=lambda:None)
        self.assertEqual(events,[])

    def test_screen_loss_after_progress_does_not_send_blind_input(self):
        events=[]
        count=[0,0]
        def observe(i):
            count[i]+=1
            if i==1 and count[i]>1:raise AmbiguousArcadeFrame('attract state')
            return obs(0)
        with self.assertRaisesRegex(PairedNavigationRejected,'view lost'):
            navigate_pair_to_ilink(observe,lambda *args:events.append(args),sleep=lambda:None)
        self.assertEqual(events,[(0,'Down'),(1,'Down')])

    def test_stuck_input_rejected(self):
        events=[]
        with self.assertRaisesRegex(PairedNavigationRejected,'did not advance'):
            navigate_pair_to_ilink(lambda i:obs(0),lambda *args:events.append(args),
                                   sleep=lambda:None,max_rounds=18,max_stall_rounds=2)
        self.assertLessEqual(len(events),4)

    def test_both_verified_before_returning(self):
        count=[0,0]
        def observe(i):count[i]+=1;return obs(6)
        r=navigate_pair_to_ilink(observe,lambda *args:self.fail('unexpected input'),
                                 sleep=lambda:None,stable_frames=3)
        self.assertEqual(count,[3,3])
        self.assertEqual(r['rounds'],3)

    def test_timeout_rejected_without_cross(self):
        rows=[0,0]
        with self.assertRaisesRegex(PairedNavigationRejected,'bounded attempts'):
            navigate_pair_to_ilink(lambda i:obs(rows[i]),lambda i,key:rows.__setitem__(i,rows[i]+1),
                                   sleep=lambda:None,max_rounds=2)

    def test_validation_requires_exactly_two(self):
        for invalid in (None,[obs(0)],[obs(0),None],[obs(0),obs(0),obs(0)],
                        [obs(-1),obs(0)]):
            with self.subTest(invalid=invalid),self.assertRaises(PairedNavigationRejected):
                next_pair_actions(invalid)

    def test_invalid_policy_rejected_before_observing(self):
        with self.assertRaises(ValueError):
            navigate_pair_to_ilink(lambda _:self.fail('observed'),lambda *_:None,
                                   sleep=lambda:None,max_rounds=0)

if __name__=='__main__':unittest.main()
