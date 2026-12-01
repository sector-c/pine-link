"""PINE EE callbacks must not leak across the DA09 topology reset boundary."""
import unittest
from research.gt3.mailbox_host import MailboxHost
from tests.test_gt3_mailbox_host import Fake


class ResetBarrierTests(unittest.TestCase):
    def setUp(self):
        self.a, self.b = Fake(), Fake()
        self.host = MailboxHost((self.a, self.b))
        self.host.step()
        for peer in (self.a, self.b):
            peer.put(peer.layout.event, bytes(4))
        self.host.step()

    def test_inflight_callback_prevents_cross_generation_delivery(self):
        self.a.request(0, 1, 0, b'abcdefgh')
        self.host.step()
        self.assertIsNotNone(self.host._published_callback[1])
        self.assertEqual(self.host.bus.generation, 0)
        self.a.request(0, 2, 0x40000000, b'')
        self.host.step()
        self.assertFalse(self.host.faulted)
        self.assertEqual(self.host.bus.generation, 1)
        self.assertEqual(self.b.read(self.b.layout.event), 1)
        self.assertEqual(self.host._published_callback[1][1], 0)
        self.assertEqual([e.selector for e in self.host.events[1]], [0xfffffffe, 0xffffffff])
        # The guest acknowledges old-generation MESSAGE before seeing RESET.
        self.b.put(self.b.layout.event, bytes(4))
        self.host.step()
        self.assertEqual(self.b.read(self.b.layout.event+4), 0xfffffffe)
        self.assertEqual(self.host._published_callback[1][1], 1)

    def test_acknowledged_old_callback_allows_reset(self):
        self.a.request(0, 1, 0, b'abcdefgh')
        self.host.step()
        self.b.put(self.b.layout.event, bytes(4))
        self.host.step()
        self.a.request(0, 2, 0x40000000, b'')
        self.host.step()
        self.assertFalse(self.host.faulted)
        self.assertEqual(self.host.bus.generation, 1)


if __name__ == '__main__': unittest.main()
