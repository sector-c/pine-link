import unittest
from hub.gt3_menu import classify_menus
from hub.gt3_phase import PhaseTracker, observe_native
from tests.test_gt3_phase import sample


def row(name='ar/top', *, decided=0, exited=0, layout=1, owner=1, seq=0, **overrides):
    data = dict(info=(('pbpx-95503', '8aa991b0', '1.10'), 0), consistent=True,
                name=name, exited=exited, decided=decided, layout=layout, owner=owner,
                watches=(0, 1, seq, 2, 3))
    data.update(overrides)
    return data


class MenuTests(unittest.TestCase):
    def check(self, phase, *rows):
        result, _ = classify_menus(rows)
        self.assertEqual(result.phase, phase)
        self.assertTrue(result.membership_locked)
        return result

    def test_linked_capture_sequence(self):
        self.check('arcade-candidate', row(), row())
        self.check('transition', row(decided=1), row(decided=1))
        self.check('mixed', row(), row('ar/connect', decided=1))
        self.check('role-settings', row('ar/connect', decided=1), row('ar/connect', decided=1))
        for page, expected in [('ar/select_course', 'course-selection'),
                               ('ar/select_class', 'class-selection'), ('ar/select_car', 'car-selection')]:
            result = self.check('mixed', row('ar/wait_other', decided=1), row(page, decided=1))
            self.assertEqual(result.peers, ('waiting', expected))
        self.check('no-active-page', row('', decided=1, layout=0, seq=692),
                   row('', decided=1, layout=0, seq=693))
        self.check('mixed', row('ar/wait_other', seq=2042), row('ar/select_course', seq=2042))
        self.check('arcade-candidate', row(seq=2042), row(seq=2042))

    def test_stale_or_missing_layout(self):
        self.check('unknown', row(layout=0), row())
        self.check('unknown', row(owner=0), row())
        self.check('mixed', row(exited=1), row())
        self.check('no-active-page', row('', layout=0), row('', layout=0))

    def test_invalid_samples(self):
        for invalid in ({}, row(consistent=False), row(decided=True), row(watches=(0,)),
                        row(info=(('pbpx-95503', 'bad', '1.10'), 0)), row(layout='bad')):
            self.check('unknown', row(), invalid)
        self.check('unknown', row())

    def test_unqualified_page_locked(self):
        self.check('unknown', row('ar/select_car_2p'), row())

    def test_postrace_history_preserved(self):
        tracker = PhaseTracker()
        status, _ = sample(frames=5, control=1, ready=True, linked=True, seq=5)
        result = observe_native(tracker, status, [row('', layout=0, seq=5)]*2)
        self.assertTrue(result.transport.frame_history)
        returned = observe_native(tracker, status, [row(seq=5)]*2)
        self.assertTrue(returned.menu.all_arcade and returned.transport.frame_history)
        self.assertTrue(returned.membership_locked)

    def test_cohort_mismatch(self):
        status, _ = sample(count=3)
        result = observe_native(PhaseTracker(), status, [row(), row()])
        self.assertEqual(result.menu.phase, 'unknown')
        self.assertTrue(result.membership_locked)
