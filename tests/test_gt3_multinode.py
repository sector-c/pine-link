import struct
import unittest
from engines.ee_rpc_relay import RpcBus, PFIM, PFIS, FRAME, REPLY, selector

class GT3MultinodeTests(unittest.TestCase):
    def test_100_exchanges_per_topology(self):
        for count in (2, 3, 4, 5, 6, 8):
            with self.subTest(nodes=count):
                bus=RpcBus(tuple(f'PINE{i:04d}'.encode() for i in range(count)))
                for i in range(count):
                    self.assertEqual(len(bus.callbacks(i)),1)
                    for j in range(count):
                        bus.submit(i,j,PFIM,0xc0000000|(j<<27))
                    self.assertEqual(len(bus.completions(i)),count)
                for seq in range(1,101):
                    for i in range(count):
                        bus.submit(i,1000+seq,PFIS,selector(0 if seq==1 else 1,seq),struct.pack('<II',i,seq).ljust(FRAME,b'\x00'))
                    bus.tick()
                    for i in range(count):
                        replies=bus.completions(i)
                        self.assertEqual(len(replies),1)
                        self.assertTrue(replies[0].submitted)
                        self.assertEqual(len(replies[0].payload),REPLY)
                        if seq>1:
                            for slot,peer in enumerate(bus.peers[i].slots):
                                self.assertEqual(struct.unpack_from('<II',replies[0].payload,slot*FRAME),(peer,seq-1))
                            self.assertEqual(replies[0].payload[count*FRAME:],bytes((8-count)*FRAME))
