"""DA09-derived callback safety checks for the PINE EE mailbox.

These tests use two synthetic EE memory peers, no replacement IRX.
"""
import unittest
from engines.ee_rpc_relay import Callback, MESSAGE, STATUS
from research.gt3.mailbox_host import MailboxHost
from tests.test_gt3_mailbox_host import Fake


class Da09EeMailboxContract(unittest.TestCase):
    def setUp(self):
        self.a, self.b = Fake(), Fake()
        self.host = MailboxHost((self.a, self.b))

    def test_publication_is_not_native_acknowledgement(self):
        self.host.step()
        self.assertEqual(self.host.callbacks, 2)
        self.assertEqual(self.host.callbacks_acknowledged, 0)
        self.assertEqual(self.host._published_callback[0][0], STATUS)
        self.host.step()
        self.assertEqual(self.host.callbacks, 2)
        self.assertEqual(self.host.callbacks_acknowledged, 0)
        self.a.put(self.a.layout.event, bytes(4))
        self.host.step()
        self.assertEqual(self.host.callbacks_acknowledged, 1)
        self.assertIsNone(self.host._published_callback[0])
        self.b.put(self.b.layout.event, bytes(4))
        self.host.step()
        self.assertEqual(self.host.callbacks_acknowledged, 2)

    def test_unknown_busy_slot_fails_closed(self):
        self.a.put(self.a.layout.event, (1).to_bytes(4, 'little'))
        with self.assertRaisesRegex(RuntimeError, 'unowned callback'):
            self.host.step()
        self.assertTrue(self.host.faulted)
        self.assertTrue(self.host.bus.closed)

    def test_poisoned_callback_state_fails_closed(self):
        self.host.step()
        self.a.put(self.a.layout.event, (4).to_bytes(4, 'little'))
        with self.assertRaisesRegex(RuntimeError, 'poisoned callback'):
            self.host.step()
        self.assertTrue(self.host.faulted)

    def test_bounded_queue_fails_closed_without_silent_drop(self):
        self.host.events[0].extend(Callback(MESSAGE,bytes(12)) for _ in range(64))
        with self.assertRaisesRegex(RuntimeError, 'PFWE callback backlog exhausted'):
            self.host.step()
        self.assertTrue(self.host.faulted)
        self.assertTrue(self.host.bus.closed)


if __name__ == '__main__':
    unittest.main()
