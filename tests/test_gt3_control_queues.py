import struct
import unittest
from unittest.mock import Mock, patch
from research.gt3 import control_queues as q


def block(channels):
    raw = bytearray(q.SIZE)
    used = sum(len(c) for c in channels)
    lists = [[b'\0'*8] * (32-used)] + channels
    n = 0
    for index, msgs in enumerate(lists):
        off = index*8
        first = q.POOL + n*16 if msgs else 0
        last = q.POOL + (n+len(msgs)-1)*16+8 if msgs else q.BASE+off
        struct.pack_into('<II',raw,off,first,last)
        if index:
            struct.pack_into('<I',raw,0x48+(index-1)*4,len(msgs))
        prev = q.BASE+off
        for i,msg in enumerate(msgs):
            addr = q.POOL+n*16
            pos = addr-q.BASE
            raw[pos:pos+8] = msg
            struct.pack_into('<II',raw,pos+8,addr+16 if i+1<len(msgs) else 0,prev)
            prev = addr+8
            n += 1
    return bytes(raw)


class ControlQueuesTests(unittest.TestCase):
    def setUp(self):
        self.raw = block([[b'\x30'+b'\0'*7], [b'\x40'+b'\0'*7]] + [[] for _ in range(6)])

    def test_valid_partition_and_payloads(self):
        channels, free = q.decode_queues(self.raw)
        self.assertEqual(channels[:2],(('3000000000000000',),('4000000000000000',)))
        self.assertEqual(free,30)

    def test_bad_pointer_backlink_tail_count_and_cycle(self):
        for offset,value in ((8,0x1000),(0xc,0),(0x48,4),(0x68+12,0),(0x68+8,q.POOL)):
            raw=bytearray(self.raw)
            struct.pack_into('<I',raw,offset,value)
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                q.decode_queues(bytes(raw))

    def test_no_guest_pointer_chasing_and_torn_snapshot_rejected(self):
        peer=Mock(); peer.connection_snapshot.return_value=(1,9)
        peer.connection_is_pinned.return_value=True
        peer.words.side_effect=lambda a: tuple(q.ANCHORS.values()) if a is q.ANCHORS else (540,)
        peer.block.return_value=self.raw
        row=dict(info=(q.EXPECTED_IDENTITY,0),consistent=True,name='ar/wait_other',watches=(0,1,0,2,3))
        with patch.object(q,'sample_menu',return_value=row):
            result=q.sample_control_queues(peer)
            self.assertEqual(result.countdown,540)
            self.assertEqual([c.args for c in peer.block.call_args_list],[(q.BASE,q.SIZE)]*2)
            peer.block.side_effect=(self.raw,bytes(q.SIZE))
            with self.assertRaisesRegex(ValueError,'changed'): q.sample_control_queues(peer)
            row['watches']=(0,1,1,2,3)
            with self.assertRaisesRegex(ValueError,'unqualified'): q.sample_control_queues(peer)
        peer.write_words.assert_not_called()
