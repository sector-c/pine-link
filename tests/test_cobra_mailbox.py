import struct
import unittest
from unittest.mock import patch

from arcade_profiles import JP
from research.cobra_mailbox.mailbox_host import Mailbox, Pair, MAGIC, MASK


class Client:
    def __init__(self, endpoint):
        self.endpoint = endpoint
        self.mem = {}
        self.commands = []
        self.fail_write = False

    def block(self, address, size):
        return b''.join(struct.pack('<I', self.mem.get(a, 0)) for a in range(address, address+size, 4))

    def read(self, address):
        return self.mem.get(address, 0)

    def call(self, raw):
        if self.fail_write:
            raise OSError('injected ambiguous write')
        for opcode, address, value in struct.iter_unpack('<BII', raw):
            assert opcode == 6
            self.commands.append((address, value))
            self.mem[address] = value
        return b''


class MailboxTests(unittest.TestCase):
    def setUp(self):
        self.a, self.b = Client('a'), Client('b')
        self.p = Pair(self.a, self.b, JP)
        self.ctrl = 0x80000000 + self.p.ctrl
        self.tx = 0x80000000 + self.p.tx
        self.rx = 0x80000000 + self.p.rx
        for c in (self.a, self.b):
            c.mem[self.ctrl] = MAGIC
            c.mem[0x80000000 + 0x75b970 + JP.data_delta] = 2
            c.mem[0x80000000 + 0xc751c0 + JP.data_delta] = self.p.tx_source

    def start(self):
        with patch.object(self.p, 'guard'):
            self.p.begin()
        for c in (self.a, self.b):
            c.mem[self.ctrl+32] = self.p.cookie

    def publish(self, client, pub=1, ack=0, raw=b'J1\x00\x01\x02\x03\x04'):
        client.mem[self.ctrl+4] = pub
        client.mem[self.ctrl+8] = ack
        client.mem[self.ctrl+12] = len(raw)
        padded = raw.ljust((len(raw)+3)&~3, b'\x00')
        for i in range(0,len(padded),4):
            client.mem[self.tx+i] = int.from_bytes(padded[i:i+4],'little')

    def test_publish_last_and_ack_source(self):
        self.start(); self.publish(self.a)
        self.assertEqual(self.p.step(),1)
        self.assertEqual(self.b.commands[-2:], [(self.ctrl+24,8),(self.ctrl+16,1)])
        self.assertEqual(self.a.commands[-1],(self.ctrl+8,1))
        self.assertEqual(self.p.step(),0)
        self.publish(self.a,2,1)
        self.assertEqual(self.p.step(),0)  # peer still owns its inbound packet
        self.b.mem[self.ctrl+20]=1
        self.assertEqual(self.p.step(),1)

    def test_wraparound(self):
        self.start(); self.publish(self.a,0,MASK)
        self.b.mem[self.ctrl+16]=self.b.mem[self.ctrl+20]=MASK
        self.assertEqual(self.p.step(),1)
        self.assertEqual(self.b.mem[self.ctrl+16],0)
        self.assertEqual(self.a.mem[self.ctrl+8],0)

    def test_wrong_header_latches_failure_before_peer_write(self):
        self.start(); self.publish(self.a,raw=b'U1\x00\x01\x02\x03\x04')
        before=list(self.b.commands)
        with self.assertRaises(RuntimeError):self.p.step()
        self.assertEqual(self.b.commands,before)
        with self.assertRaises(RuntimeError):self.p.step()

    def test_ambiguous_write_never_acked_or_retried(self):
        self.start(); self.publish(self.a);self.b.fail_write=True
        with self.assertRaises(OSError):self.p.step()
        self.assertEqual(self.a.mem[self.ctrl+8],0)
        self.b.fail_write=False
        with self.assertRaises(RuntimeError):self.p.step()

    def test_stale_mailbox_preflight_writes_neither(self):
        self.b.mem[self.ctrl+28]=5
        with patch.object(self.p,'guard'):
            with self.assertRaises(RuntimeError):self.p.begin()
        self.assertEqual(self.a.commands+self.b.commands,[])

    def test_bad_cookie_and_sequence(self):
        self.start(); self.b.mem[self.ctrl+28]=self.p.cookie ^ 1
        with self.assertRaises(RuntimeError):self.p.step()
        with self.assertRaises(RuntimeError):Mailbox(MAGIC,3,0,7,0,0,0,1,1).validate(1)
