"""Offline tests. Set TC4LOAD_ELF to a locally extracted original for replay."""
import hashlib
import os
from pathlib import Path
import struct
import tempfile
import unittest
from research.tc4 import native_boundary as b
from research.tc4.native_socket_model import NativeSocketPair, ClosedPair


def packet(kind=0, seq=0, payload=b'hello', frame=1, flags=3):
    if kind & 0xfff:
        return struct.pack('<7I',64,kind,frame,flags,64,0,seq).ljust(1088,b'\0')
    header = struct.pack('<7I',64+len(payload)+16,kind,frame,flags,64,len(payload)+16,seq)
    return (header.ljust(64,b'\0')+payload+hashlib.md5(payload).digest()).ljust(1088,b'\0')


class HostContract(unittest.TestCase):
    def test_byte_exact_fifo_and_two_directions(self):
        p=NativeSocketPair(1); a,c=p.endpoints
        packets=[packet(1),packet(2,1),packet(0x9007,2),packet(0x5000,3)]
        for raw in packets: self.assertEqual(p.send(a,raw),1088)
        p.send(c,packet(8))
        self.assertEqual(p.receive(a),packet(8))
        self.assertEqual([p.receive(c) for _ in packets],packets)
        self.assertIsNone(p.receive(c))

    def test_copy_owns_payload(self):
        p=NativeSocketPair(1); a,c=p.endpoints
        raw=bytearray(packet()); expected=bytes(raw)
        p.send(a,raw); raw[64]=0
        self.assertEqual(p.receive(c),expected)

    def test_multiblock_is_not_reassembled_or_rewritten(self):
        p=NativeSocketPair(1); a,c=p.endpoints
        blocks=[packet(seq=1,payload=b'a'*1008,flags=1),packet(seq=2,flags=0x10002)]
        for raw in blocks: p.send(a,raw)
        self.assertEqual([p.receive(c),p.receive(c)],blocks)

    def test_sustained_bidirectional_handoff(self):
        p=NativeSocketPair(3); a,c=p.endpoints
        for n in range(1000):
            x=packet(seq=n,frame=n); y=packet(seq=n,frame=n+1)
            p.send(a,x); p.send(c,y)
            self.assertEqual((p.receive(a),p.receive(c)),(y,x))

    def test_overflow_faults_both(self):
        p=NativeSocketPair(1,capacity=1); a,c=p.endpoints
        p.send(a,packet())
        with self.assertRaises(ClosedPair): p.send(a,packet())
        with self.assertRaises(ClosedPair): p.receive(c)
        with self.assertRaises(ClosedPair): p.send(c,packet())

    def test_corrupt_md5_faults_both(self):
        p=NativeSocketPair(1); a,c=p.endpoints
        raw=bytearray(packet()); raw[64]^=1
        with self.assertRaises(ValueError): p.send(a,raw)
        with self.assertRaises(ClosedPair): p.receive(c)

    def test_unknown_control_faults(self):
        p=NativeSocketPair(1); a,c=p.endpoints
        with self.assertRaises(ValueError): p.send(a,packet(9))
        with self.assertRaises(ClosedPair): p.receive(c)

    def test_close_discards_and_stale_epoch_rejected(self):
        p=NativeSocketPair(1); a,c=p.endpoints; p.send(a,packet()); p.close(c)
        with self.assertRaises(ClosedPair): p.receive(c)
        new=NativeSocketPair(2)
        with self.assertRaises(ClosedPair): new.send(a,packet())
        self.assertIsNone(new.receive(new.endpoints[1]))

    def test_equal_generation_is_not_an_endpoint_capability(self):
        p=NativeSocketPair(1); q=NativeSocketPair(1)
        with self.assertRaises(ClosedPair): q.send(p.endpoints[0],packet())
        self.assertIsNone(q.receive(q.endpoints[1]))

    def test_wrong_elf_refused(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'TC4LOAD'; path.write_bytes(b'not an elf')
            with self.assertRaises(ValueError): b.inspect_elf(path)


@unittest.skipUnless(os.environ.get('TC4LOAD_ELF'), 'local original ELF required')
class RealInstructionReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.elf=b.inspect_elf(os.environ['TC4LOAD_ELF'])

    def test_replay_sustained(self):
        r=b.replay_ownership(self.elf,240)
        self.assertEqual((r['native_tx_retirements'],r['native_rx_publications_and_retirements']), (240,480))
        self.assertEqual((r['final_tx_free'],r['final_rx_free']),(60,60))

    def test_disconnected_rx_not_published(self):
        ptr=0x900000; m=dict.fromkeys(b.HEADS,0)
        m.update({b.FLAGS:0,b.RX_BUSY:ptr,ptr+b.NEXT:0,ptr+b.PREV:0})
        self.assertEqual(b.Replay(self.elf,m).run('rx_publish',{5:ptr}),0x362728)
        self.assertEqual(m[b.RX_READY],0); self.assertEqual(m[b.RX_BUSY],ptr)

    def test_tx_recycle_empty_free_list(self):
        ptr=0x800000; m=dict.fromkeys(b.HEADS,0)
        m.update({b.TX_FLIGHT:ptr,ptr+b.NEXT:0,ptr+b.PREV:0})
        b.Replay(self.elf,m).run('tx_recycle')
        self.assertEqual(b.chain(m,b.TX_FREE),(ptr,)); self.assertEqual(m[b.TX_FLIGHT],0)

    def test_tx_detach_preserves_remaining_queue(self):
        a,c=0x800000,0x800480; m=dict.fromkeys(b.HEADS,0)
        b.set_list(m,b.TX_QUEUE,(a,c))
        b.Replay(self.elf,m).run('tx_detach',{5:a})
        self.assertEqual(b.chain(m,b.TX_QUEUE),(c,))
        self.assertEqual(b.chain(m,b.TX_FLIGHT),(a,))

    def test_rx_recycle_empty_free_list(self):
        ptr=0x900000; m=dict.fromkeys(b.HEADS,0)
        m.update({b.RX_READY:ptr,ptr+b.NEXT:0,ptr+b.PREV:0})
        b.Replay(self.elf,m).run('rx_recycle')
        self.assertEqual(b.chain(m,b.RX_FREE),(ptr,)); self.assertEqual(m[b.RX_READY],0)

if __name__=='__main__': unittest.main()
