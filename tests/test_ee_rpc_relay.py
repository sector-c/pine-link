import struct
import unittest
from engines.ee_rpc_relay import *


class Tests(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.bus = RpcBus([b'\0'*7+b'\x01', b'\0'*7+b'\x02'], clock=lambda:self.now)
        for i in range(2): self.bus.callbacks(i)
        self.a, self.b = b'A'*FRAME, b'B'*FRAME

    def enable(self):
        for i in range(2):
            for n in range(2): self.bus.submit(i, n, PFIM, 0xC0000000 | n << 27)
            self.bus.completions(i)

    def send(self, i, rid, mode, seq, frame): self.bus.submit(i,rid,PFIS,selector(mode,seq),frame)

    def test_topology(self):
        a,b = self.bus.topology(0),self.bus.topology(1)
        self.assertEqual(len(a),76); self.assertEqual(a[:8],b[8:16]); self.assertEqual(a[8:16],b[:8])
        self.assertEqual(struct.unpack_from('<III',a,64),(2,3,0))

    def test_control_no_local_echo(self):
        self.bus.submit(0,1,PFIM,0,b'abcdefgh')
        self.assertEqual(self.bus.completions(0)[0].payload,b'')
        self.assertFalse(self.bus.callbacks(0))
        self.assertEqual(self.bus.callbacks(1),(Callback(MESSAGE,b'\x01\0\0\0abcdefgh'),))

    def test_pipelined_100_frames(self):
        self.enable()
        self.send(0,2,0,1,self.a); self.send(1,2,0,1,self.b)
        for i in range(2): self.assertEqual(self.bus.completions(i)[0].payload,bytes(REPLY))
        for n in range(2,102):
            a,b=bytes([n])*FRAME,bytes([n+100])*FRAME
            self.send(0,n,1,n,a); self.send(1,n,1,n,b)
            x,y=self.bus.completions(0)[0],self.bus.completions(1)[0]
            self.assertEqual(x.payload[:2*FRAME],self.a+self.b)
            self.assertEqual(y.payload[:2*FRAME],self.b+self.a)
            self.assertTrue(x.submitted and y.submitted)
            self.a,self.b=a,b

    def test_future_reinsert_and_no_send(self):
        self.enable(); self.send(0,3,3,5,self.a);self.send(1,3,3,5,self.b)
        for i in range(2): self.bus.completions(i)
        self.send(0,4,1,5,b'X'*FRAME)
        c=self.bus.completions(0)[0]
        self.assertEqual(struct.unpack_from('<I',c.payload)[0],FUTURE)
        self.assertFalse(c.submitted); self.assertEqual(list(self.bus.peers[0].queues[1]),[(5,self.b)])
        self.assertEqual(list(self.bus.peers[1].queues[0]),[(5,self.a)])

    def test_stale_discard(self):
        self.enable()
        for n in (1,2):
            self.send(0,n,0,n,self.a); self.send(1,n,0,n,self.b)
            for i in range(2): self.bus.completions(i)
        self.send(0,5,1,3,b'X'*FRAME)
        self.assertEqual(self.bus.completions(0)[0].payload[:2*FRAME],self.a+self.b)

    def test_timeout_and_no_send(self):
        self.enable(); self.send(0,3,1,2,self.a)
        self.assertFalse(self.bus.completions(0)); self.now=4; self.bus.tick()
        c=self.bus.completions(0)[0]; self.assertEqual(struct.unpack_from('<I',c.payload)[0],FAILURE)
        self.assertFalse(c.submitted); self.assertFalse(self.bus.peers[1].queues[0])

    def test_wait_then_peer_arrives(self):
        self.enable(); self.send(0,3,0,1,self.a); self.bus.completions(0)
        self.send(0,4,1,2,self.a);self.assertFalse(self.bus.completions(0))
        self.send(1,3,0,1,self.b)
        self.assertEqual(self.bus.completions(0)[0].payload[:2*FRAME],self.a+self.b)

    def test_minimum_filter(self):
        self.enable(); self.send(0,3,3,4,self.a);self.bus.completions(0)
        self.send(1,3,0,2,self.b);self.bus.completions(1)
        self.assertFalse(self.bus.peers[0].queues[1])

    def test_full_fifo_waits(self):
        self.enable()
        for n in range(1,4): self.send(0,n,0,n,self.a);self.bus.completions(0)
        self.send(0,4,0,4,self.a)
        self.assertFalse(self.bus.completions(0)); self.assertEqual(len(self.bus.peers[1].queues[0]),3)
        self.now=4; self.bus.tick(); self.assertFalse(self.bus.completions(0)[0].submitted)

    def test_reset_cancels(self):
        self.enable();self.send(0,3,1,2,self.a)
        self.bus.submit(1,8,PFIM,0x40000000)
        self.assertTrue(self.bus.completions(0)[0].cancelled)
        self.assertEqual(self.bus.callbacks(0)[0],Callback(RESET,b''))
        self.assertFalse(self.bus.peers[0].members)

    def test_busy_and_duplicate(self):
        self.enable();self.send(0,3,1,2,self.a)
        with self.assertRaises(ValueError): self.bus.submit(0,3,PFIM,0,b'12345678')
        with self.assertRaises(RuntimeError): self.send(0,4,1,2,self.a)
        self.bus.submit(0,5,PFIM,0,b'12345678');self.assertEqual(self.bus.completions(0)[0].request_id,5)

    def test_close(self):
        self.enable();self.send(0,3,1,2,self.a);self.bus.close()
        self.assertTrue(self.bus.completions(0)[0].cancelled)
        with self.assertRaises(RuntimeError): self.send(1,4,1,2,self.b)

    def test_bad_input(self):
        for args in [(0,1,PFIM,0,b'x'),(0,1,PFIS,selector(1,1),b'x'),(0,1,PFIM,0xF8000000,b''),(0,1,123,0,b'')]:
            with self.assertRaises(ValueError): self.bus.submit(*args)
        self.assertFalse(self.bus.peers[0].outstanding)

    def test_other_class_updates_floor(self):
        self.bus.submit(0,1,PFIS,0x40000005,self.a)
        self.assertEqual(self.bus.peers[0].minimum,5); self.assertFalse(self.bus.completions(0)[0].submitted)

    def test_guid_validation(self):
        for g in [[b'a'*8,b'a'*8],[bytes(8),b'a'*8],[b'a',b'b']]:
            with self.assertRaises(ValueError): RpcBus(g)

    def test_selector_bounds(self):
        self.assertEqual(decode(selector(3,MASK)),(2,3,MASK))
        with self.assertRaises(ValueError): selector(1,MASK+1)

if __name__=='__main__': unittest.main()
