"""Unacknowledged native PFWE work must not stall PINE indefinitely."""
import unittest
from engines.ee_rpc_relay import RpcBus
from research.gt3.mailbox_host import MailboxHost
from tests.test_gt3_mailbox_host import Fake


class CallbackTimeoutTests(unittest.TestCase):
    def setUp(self):
        self.now=[10.0]
        self.clock=lambda:self.now[0]
        self.a,self.b=Fake(),Fake()
        self.host=MailboxHost((self.a,self.b),
                              bus=RpcBus((b'PINE0001',b'PINE0002'),clock=self.clock),
                              callback_ack_timeout=20)

    def test_native_receipt_timeout_is_fail_closed(self):
        self.host.step()  # two original STATUS callbacks published
        self.now[0]=29.0
        self.host.step()
        self.now[0]=30.01
        with self.assertRaisesRegex(RuntimeError,'native PFWE callback receipt timed out'):
            self.host.step()
        self.assertTrue(self.host.faulted)
        self.assertEqual(self.a.read(self.a.layout.event),1)
        self.assertEqual(self.b.read(self.b.layout.event),1)
        self.assertEqual(self.host.callbacks_acknowledged,0)
        with self.assertRaisesRegex(RuntimeError,'session faulted'):
            self.host.step()

    def test_guest_receipt_resets_acknowledgement_clock(self):
        self.host.step()
        self.now[0]=29.0
        for p in (self.a,self.b):
            p.put(p.layout.event,bytes(4))
        self.host.step()
        self.now[0]=50.0
        self.host.step()
        self.assertFalse(self.host.faulted)
        self.assertEqual(self.host.callbacks_acknowledged,2)

    def test_timeout_requires_bounded_positive_number(self):
        for bad in (0,-1,60.01,True,float('nan')):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                MailboxHost((Fake(),Fake()),callback_ack_timeout=bad)


if __name__ == '__main__': unittest.main()
