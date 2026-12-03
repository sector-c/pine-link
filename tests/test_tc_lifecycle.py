"""TC2/TC3 ring relay lifecycle: crash leftovers, safe cleanup and hold."""
import os
import unittest
from unittest.mock import Mock, patch

from engines.ee_ring_relay import Held, RingRelay, hold_seconds
from hub.legacy_auto import RetailPairDriver
from tests import test_virtual_nodes as tv


class LeftoverPatchTests(unittest.TestCase):
    setUp = tv.BindingTests.setUp
    endpoint = tv.BindingTests.endpoint
    activate = tv.BindingTests.activate

    def test_crash_leftover_patch_is_adopted_and_restored(self):
        word = self.c['replacements'][1]
        self.bm[self.c['address']] = word
        self.bm[self.pub] = 1
        with patch('builtins.print'):
            self.assertTrue(self.activate())
        self.b.call.assert_not_called()
        self.assertEqual(self.session.adopted, ['28012'])
        self.session.close()
        self.assertEqual(self.bm[self.c['address']], self.c['original'])

    def test_foreign_or_misallocated_patch_still_refused(self):
        for word, endpoint in ((0x12345678, 'b'), (self.c['replacements'][1], 'a')):
            with self.subTest(word=hex(word), endpoint=endpoint):
                self.setUp()
                mem = self.bm if endpoint == 'b' else self.am
                mem[self.c['address']] = word
                with self.assertRaisesRegex(RuntimeError, 'restart VM'):
                    self.activate()
                self.a.call.assert_not_called(); self.b.call.assert_not_called()

    def test_disconnected_socket_is_not_proof_of_process_death(self):
        self.assertTrue(self.activate())
        self.b.info.side_effect = ConnectionRefusedError('closed')
        with self.assertRaisesRegex(RuntimeError, 'process death unverified'):
            self.session.close()

    def test_frozen_emulator_stays_unconfirmed(self):
        self.assertTrue(self.activate())
        self.b.info.side_effect = TimeoutError('timed out')
        with self.assertRaises(RuntimeError):
            self.session.close()


class HubCleanupTests(unittest.TestCase):
    def driver(self, restoration):
        engine = Mock(restoration=restoration)
        d = RetailPairDriver(Mock(engine='ee-ring-relay-v1'), engine)
        d.error = RuntimeError('VM not running'); d.may_have_written = True
        return d

    def test_confirmed_restoration_is_not_quarantined(self):
        self.driver('confirmed').close(())

    def test_unconfirmed_restoration_still_raises(self):
        for value in ('unconfirmed', None):
            with self.assertRaisesRegex(RuntimeError, 'cleanup unconfirmed'):
                self.driver(value).close(())


class HoldTests(unittest.TestCase):
    def test_default_off_and_bounds(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(hold_seconds(), 0)
        with patch.dict(os.environ, {'PINE_LINK_HOLD_SECONDS': '30'}, clear=True):
            self.assertEqual(hold_seconds(), 30)
        with patch.dict(os.environ, {'PINE_LINK_EXPERIMENTAL_HOLD_SECONDS': '999'}, clear=True):
            self.assertEqual(hold_seconds(), 120)
        with patch.dict(os.environ, {'PINE_LINK_HOLD_SECONDS': 'x'}, clear=True):
            self.assertEqual(hold_seconds(), 0)

    def test_paused_vm_raises_held_only_when_enabled(self):
        engine = RingRelay.__new__(RingRelay)
        engine.protocol = Mock(identity=('id',), signatures=())
        p = Mock(); p.info.return_value = (('id',), 1)
        engine.hold = 0
        with self.assertRaisesRegex(RuntimeError, 'VM not running'):
            engine.check(p)
        engine.hold = 5
        with self.assertRaises(Held):
            engine.check(p)


if __name__ == '__main__':
    unittest.main()
