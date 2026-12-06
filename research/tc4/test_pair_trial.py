import hashlib
import struct
import unittest

import pair_trial as t
from engines.system256_tc4_fingerprint import SIGNATURES


class Model:
    def __init__(self,role):
        self.m = dict(SIGNATURES)
        self.obj = 0x600000
        self.base = 0x800000
        self.role = role
        self.m.update({t.OBJ:self.obj,t.FLAGS:0x410,self.obj+0x5888:role,
                       0xc20f10:0xffffffff,0x5ac8ec:1})
        for i,key in enumerate((t.TX_FREE,t.RX_FREE)):
            base = self.base + i*0x20000
            self.m[key] = base
            for j in range(60):
                addr = base+j*0x480
                self.m[addr+t.NEXT] = addr+0x480 if j<59 else 0
                self.m[addr+t.PREV] = addr-0x480 if j else 0

    def read(self,a): return self.m.get(a,0)
    def words(self,addrs): return tuple(self.read(a) for a in addrs)
    def block(self,a,n): return b''.join(struct.pack('<I',self.read(a+i)) for i in range(0,n,4))
    def connection_snapshot(self): return 1,None
    def pin_connection(self,epoch): pass

    def write_words(self,pairs):
        for a,v in pairs:
            self.m[a] = v
            if a==t.FLAGS:
                self.m[self.obj+0x5864] = 3
                self.m[t.TX_QUEUE] = self.base
                for i in range(8):
                    payload = bytes([i,self.role])
                    data = struct.pack('<7I',82,0,1000*self.role+i,3,64,18,0).ljust(64,b'\0')
                    data = (data+payload+hashlib.md5(payload).digest()).ljust(t.SIZE,b'\0')
                    ptr = self.base+i*0x480
                    for j,(word,) in enumerate(struct.iter_unpack('<I',data)):
                        self.m[ptr+4*j] = word
                self.m[self.base+7*0x480+t.NEXT] = 0
                self.m[t.TX_FREE] = self.base+8*0x480
                self.m[self.m[t.TX_FREE]+t.PREV] = 0
            if a==t.RX_READY:
                assert self.read(self.read(t.RX_FREE)+t.PREV)==0
                block = t.decode_data(self.block(v,t.SIZE))
                self.m[0x5acf68] = block.frame
                self.m[self.obj+0x5840] = len(block.payload)
                self.m[v+t.NEXT] = self.m[t.RX_FREE]
                self.m[self.m[t.RX_FREE]+t.PREV] = v
                self.m[t.RX_FREE] = v
                self.m[a] = 0


class Trial(unittest.TestCase):
    def test_pair(self):
        cabs = [t.Cabinet(Model(r)) for r in (0,1)]
        t.run(cabs,8)
        for c in cabs:
            self.assertEqual(t.inventory(c.p,t.RX_FREE),c.rx)

    def test_same_role(self):
        cabs = [t.Cabinet(Model(0)) for _ in range(2)]
        with self.assertRaisesRegex(RuntimeError,'distinct'):
            t.run(cabs,1)
        self.assertTrue(all(c.p.read(t.FLAGS)==0x410 for c in cabs))
