import struct, unittest
from research.gt3.mailbox_host import *

class Fake:
    def __init__(self, base=BASE):
        self.layout=MailboxLayout(base)
        self.mem=bytearray(0x2000); self.writes=[]; self.put(self.layout.proof,struct.pack('<I',MAGIC))
    def block(self,a,n):return bytes(self.mem[a-self.layout.base:a-self.layout.base+n])
    def read(self,a):return words(self.block(a,4))[0]
    def put(self,a,b):self.mem[a-self.layout.base:a-self.layout.base+len(b)]=b
    def write_block(self,a,b):self.writes.append((a,b));self.put(a,b)
    def request(self,lane,rid,sel,payload):
        a=self.layout.slots[lane];self.put(a,struct.pack('<7I',1,rid,sel,len(payload),REPLY if lane else 0,0,0));self.put(a+32,payload)

class HostTests(unittest.TestCase):
    def setUp(self):
        self.a,self.b=Fake(),Fake();self.host=MailboxHost((self.a,self.b))
    def test_completion_guest_state_unchanged(self):
        self.a.request(0,1,0,b'abcdefgh');self.host.step();self.assertEqual(self.a.read(SLOT[0]),1);self.assertEqual(self.a.read(SLOT[0]+24),1)
        self.assertFalse(any(a==SLOT[0] for a,b in self.a.writes));self.host.step();self.assertEqual(self.host.submitted,1)
    def test_callback_ack_and_remote_message(self):
        self.a.request(0,1,0,b'abcdefgh');self.host.step();self.assertEqual(self.b.read(EVENT+4),0xffffffff)
        self.b.put(EVENT,bytes(4));self.host.step();self.assertEqual(self.b.read(EVENT+4),0xfffffffc);self.assertEqual(self.b.block(EVENT+16,12),b'\x01\0\0\0abcdefgh')
    def test_poison_refused(self):
        self.a.put(SLOT[0],struct.pack('<I',4));self.assertRaises(RuntimeError,self.host.step);self.assertEqual(self.a.writes,[])
    def test_stale_request_refused(self):
        self.a.request(0,1,0,b'abcdefgh');self.host.step();self.a.request(0,1,0,b'abcdefgh');self.assertRaises(RuntimeError,self.host.step)
    def test_wrong_magic_refused(self):
        self.a.put(PROOF,bytes(4));self.assertRaises(RuntimeError,self.host.step);self.assertEqual(self.a.writes,[])
    def test_bad_length_refused(self):
        self.a.request(0,1,0,b'abcd');self.assertRaises(RuntimeError,self.host.step);self.assertEqual(self.a.writes,[])
    def test_reply_payload_before_reply_id(self):
        self.a.request(1,1,0x80000001,b'A'*124);self.host.step();a=SLOT[1];indices={addr:i for i,(addr,_) in enumerate(self.a.writes)}
        self.assertLess(indices[a+160],indices[a+24]);self.assertLess(indices[a+20],indices[a+24]);self.assertEqual(self.a.read(a),1)

class RelocatedMailboxTests(unittest.TestCase):
    def test_distinct_allocations(self):
        a,b=Fake(0x01d205c0),Fake(0x01801000)
        h=MailboxHost((a,b),layouts=(a.layout,b.layout))
        a.request(0,1,0,b'abcdefgh')
        h.step()
        self.assertEqual(a.read(a.layout.slots[0]+24),1)
        self.assertEqual(b.read(b.layout.event+4),0xffffffff)
        b.put(b.layout.event,bytes(4))
        h.step()
        self.assertEqual(b.block(b.layout.event+16,12),struct.pack('<I',1)+b'abcdefgh')
        for p in (a,b):
            self.assertTrue(all(p.layout.base <= addr and addr+len(data) <= p.layout.proof
                                for addr,data in p.writes))

    def test_wrong_second_endpoint_preflight(self):
        a,b=Fake(),Fake(0x01801000)
        b.put(b.layout.proof,bytes(4))
        h=MailboxHost((a,b),layouts=(a.layout,b.layout))
        a.request(0,1,0,b'abcdefgh')
        with self.assertRaises(RuntimeError):
            h.step()
        self.assertEqual(h.submitted,0)
        self.assertEqual(a.writes,[])

    def test_layout_validation(self):
        for base in (0,0x110001,0x01ffffc0,True):
            with self.subTest(base=base), self.assertRaises(ValueError):
                MailboxLayout(base)
        a,b=Fake(),Fake()
        with self.assertRaises(ValueError):
            MailboxHost((a,b),layouts=(a.layout,))
        with self.assertRaises(ValueError):
            MailboxHost((a,a))
