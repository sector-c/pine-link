"""Host fault containment: no best-effort resume after a partial PINE write."""
import struct
import unittest

from research.gt3.mailbox_host import MailboxHost, SLOT
from tests.test_gt3_mailbox_host import Fake


class BrokenWriter(Fake):
    def write_block(self, address, data):
        if address == self.layout.slots[0] + 24:
            raise OSError('simulated disconnection during reply publication')
        super().write_block(address, data)


class RelayFaultTests(unittest.TestCase):
    def test_poisoned_second_console_blocks_first_submission(self):
        a,b=Fake(),Fake()
        a.request(0,1,0,b'abcdefgh')
        b.put(b.layout.slots[0],struct.pack('<I',4))
        host=MailboxHost((a,b))
        with self.assertRaisesRegex(RuntimeError,'poisoned'):
            host.step()
        self.assertTrue(host.faulted)
        self.assertEqual(host.submitted,0)
        self.assertEqual(host.active,{})
        self.assertFalse(a.writes)
        b.put(b.layout.slots[0],struct.pack('<I',0))
        with self.assertRaisesRegex(RuntimeError,'session faulted'):
            host.step()
        self.assertFalse(a.writes)

    def test_bad_second_payload_fails_before_any_bus_submission(self):
        a,b=Fake(),Fake()
        a.request(0,1,0,b'abcdefgh')
        b.request(0,1,0,b'bad')
        host=MailboxHost((a,b))
        with self.assertRaisesRegex(RuntimeError,'invalid request lengths'):
            host.step()
        self.assertEqual(host.submitted,0)
        self.assertTrue(host.faulted)

    def test_no_automatic_retry_after_unconfirmed_pine_write(self):
        a,b=BrokenWriter(),Fake()
        a.request(0,1,0,b'abcdefgh')
        host=MailboxHost((a,b))
        with self.assertRaisesRegex(OSError,'simulated disconnection'):
            host.step()
        before=list(a.writes)
        self.assertTrue(host.faulted)
        self.assertTrue(host.bus.closed)
        with self.assertRaisesRegex(RuntimeError,'session faulted'):
            host.step()
        self.assertEqual(a.writes,before)

    def test_generation_token_guards_each_endpoint(self):
        a,b=Fake(),Fake(0x01801000)
        a.put(a.layout.proof+0x18,struct.pack('<I',0x12345678))
        b.put(b.layout.proof+0x18,struct.pack('<I',0x87654321))
        host=MailboxHost((a,b),layouts=(a.layout,b.layout),
                         session_tokens=(0x12345678,0x87654321))
        a.request(0,1,0,b'abcdefgh')
        host.step()
        self.assertFalse(host.faulted)
        self.assertEqual(host.completed,1)
        b.put(b.layout.proof+0x18,struct.pack('<I',0))
        with self.assertRaisesRegex(RuntimeError,'generation mismatch'):
            host.step()
        self.assertTrue(host.faulted)

    def test_generation_mismatch_rejects_before_any_publication(self):
        a,b=Fake(),Fake()
        a.request(0,1,0,b'abcdefgh')
        host=MailboxHost((a,b),session_tokens=(11,22))
        with self.assertRaisesRegex(RuntimeError,'generation mismatch'):
            host.step()
        self.assertEqual(host.submitted,0)
        self.assertFalse(a.writes)

    def test_bad_generation_token_inputs(self):
        a,b=Fake(),Fake()
        for tokens in ((1,), (0,2), (1,True), (-1,2), (1,0x100000000)):
            with self.subTest(tokens=tokens),self.assertRaises(ValueError):
                MailboxHost((a,b),session_tokens=tokens)

    def test_normal_completions_remain_unchanged(self):
        a,b=Fake(),Fake()
        a.request(0,1,0,b'abcdefgh')
        host=MailboxHost((a,b))
        host.step()
        self.assertFalse(host.faulted)
        self.assertEqual(a.read(SLOT[0]+24),1)
        self.assertEqual(host.completed,1)


if __name__ == '__main__':
    unittest.main()
