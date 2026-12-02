import unittest
from dataclasses import replace

from research.gt3.automatic_gate_model import Admission, GateModel, GateRejected, Phase


OK = Admission(True, True, True, True, True, True, True)


def armed():
    g = GateModel(1)
    g.stage(1, OK)
    g.arm(1, OK)
    return g


def installing():
    g = armed()
    g.attach(1, OK)
    g.dispatch(1, OK)
    return g


class GateModelTests(unittest.TestCase):
    def test_status_order_and_one_shot_dispatch(self):
        g = GateModel(1)
        self.assertEqual(g.status, 0)
        g.stage(1, OK)
        g.arm(1, OK)
        g.attach(1, OK)
        self.assertEqual(g.status, 0)
        self.assertEqual(g.dispatch(1, OK), 'begin-transaction')
        self.assertEqual(g.status, 1)
        for n in range(14):
            g.observe_progress(n, readback_ok=True)
            self.assertFalse(g.can_publish_mailbox)
        g.finish(1, OK, visibility_verified=True)
        self.assertEqual(g.status, 2)
        self.assertTrue(g.can_publish_mailbox)
        self.assertEqual(g.dispatch(1, OK), 'already-installed')
        self.assertEqual(g.applied, 13)

    def test_early_stock_fallback_does_not_arm_later(self):
        for staged in (False, True):
            with self.subTest(staged=staged):
                g = GateModel(1)
                if staged:
                    g.stage(1, OK)
                self.assertEqual(g.dispatch(1, replace(OK, payload_verified=False)), 'stock-fallback')
                self.assertEqual(g.applied, 0)
                with self.assertRaises(GateRejected):
                    (g.arm if staged else g.stage)(1, OK)
                self.assertFalse(g.can_publish_mailbox)

    def test_all_admission_checks_mandatory(self):
        for field in vars(OK):
            with self.subTest(field=field):
                g = GateModel(1)
                with self.assertRaises(GateRejected):
                    g.stage(1, replace(OK, **{field: False}))
                self.assertIs(g.phase, Phase.FAILED)

    def test_armed_entry_before_attach_rejected(self):
        g = armed()
        with self.assertRaises(GateRejected):
            g.dispatch(1, OK)
        self.assertEqual(g.applied, 0)

    def test_duplicate_attach_rejected(self):
        g = armed()
        g.attach(1, OK)
        with self.assertRaises(GateRejected):
            g.attach(1, OK)

    def test_stale_epoch_rejected(self):
        g = armed()
        with self.assertRaises(GateRejected):
            g.attach(2, OK)

    def test_inventory_change_before_dispatch_rejected(self):
        g = armed()
        g.attach(1, OK)
        g.inventory = ('unexpected',) + g.inventory[1:]
        with self.assertRaises(GateRejected):
            g.dispatch(1, OK)

    def test_interruption_at_every_progress_boundary_is_terminal(self):
        for n in range(14):
            with self.subTest(applied=n):
                g = installing()
                g.observe_progress(n, readback_ok=True)
                with self.assertRaises(GateRejected):
                    g.interrupt()
                self.assertIsNone(g.status)
                self.assertFalse(g.can_publish_mailbox)
                with self.assertRaises(GateRejected):
                    g.dispatch(1, OK)

    def test_readback_failure_and_counter_regression(self):
        for count, ok in ((4, False), (2, True), (14, True)):
            with self.subTest(count=count, ok=ok):
                g = installing()
                g.observe_progress(3, readback_ok=True)
                with self.assertRaises(GateRejected):
                    g.observe_progress(count, readback_ok=ok)
                self.assertFalse(g.can_publish_mailbox)

    def test_no_publication_without_complete_visibility(self):
        for n, visible in ((12, True), (13, False), (13, None)):
            with self.subTest(n=n, visible=visible):
                g = installing()
                g.observe_progress(n, readback_ok=True)
                with self.assertRaises(GateRejected):
                    g.finish(1, OK, visibility_verified=visible)
                self.assertFalse(g.can_publish_mailbox)

    def test_reentrant_dispatch_rejected(self):
        g = installing()
        with self.assertRaises(GateRejected):
            g.dispatch(1, OK)
        self.assertIs(g.phase, Phase.FAILED)

    def test_installed_inventory_loss_rejected(self):
        g = installing()
        g.observe_progress(13, readback_ok=True)
        g.finish(1, OK, visibility_verified=True)
        g.inventory = ('original',) + g.inventory[1:]
        self.assertFalse(g.can_publish_mailbox)
        with self.assertRaises(GateRejected):
            g.dispatch(1, OK)


if __name__ == '__main__':
    unittest.main()
