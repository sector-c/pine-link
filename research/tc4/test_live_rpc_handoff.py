"""Research handoff contract tests; no running emulator required."""
import hashlib
import os
from pathlib import Path
import struct
import tempfile
import unittest
from .live_rpc_handoff import Service, Peer, CONTEXTS, MB_OFFSET, ADDR, IPS, PORT, SIZE, pack, MASK, OBJ, FLAGS, SOCKET, ERROR, FRAME
from .stage_rpc_handoff import stage, shim_bytes, OFFSET, END, ENTRY


def padded(data,n):return data.ljust(n,b'\0')

class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.now=0.;self.s=Service(lambda:self.now)

    def call(self,i,lane,op,data=b'',n=64,reply=64,seq=1):
        return self.s.response(i,lane,seq,op,padded(data,n),reply)

    def open_pair(self):
        handles=[]
        for i in range(2):
            name=IPS[1-i].encode()+b'\0'
            self.call(i,'tx',6,pack(0,-1,0,0,len(name))+name)
            h,=struct.unpack('<I',self.call(i,'tx',1,pack(0,0,PORT)+ADDR[1-i]+pack(0),128))
            self.call(i,'tx',2,pack(h,MASK));handles.append(h)
        return handles

    def test_native_startup_and_idle_event(self):
        self.assertEqual(self.call(0,'interface',30,n=0),pack(0))
        self.assertEqual(self.call(0,'interface',8,pack(2)),pack(1,1))
        self.assertEqual(self.call(0,'interface',9,pack(1,2,256),320,320),pack(0,2,256)+padded(b'eth0\0',256))
        self.assertEqual(self.call(0,'interface',32,pack(0x963b0,3,256,0x30687465)),pack(0))
        self.assertEqual(self.call(0,'interface',35,n=0),pack(0,1,1))
        self.assertEqual(self.call(0,'interface',35,n=0),pack(0,1,3))
        self.assertIsNone(self.call(0,'interface',35,n=0));self.now=.5
        self.assertEqual(self.call(0,'interface',35,n=0),pack(0,1,0))

    def test_reject_unknown_operation_and_wrong_sizes(self):
        for lane,op,n in [('rx',14,1152),('interface',99,64),('tx',14,64)]:
            with self.subTest(op=op),self.assertRaises(RuntimeError):self.call(0,lane,op,n=n)

    def test_opaque_send_and_pending_receive(self):
        a,b=self.open_pair()
        self.assertIsNone(self.call(1,'rx',13,pack(b,0,SIZE,500),reply=1152,seq=8))
        data=bytes(range(256))*4+bytes(64)
        self.assertEqual(len(data),SIZE)
        self.assertEqual(self.call(0,'tx',14,pack(a,0,SIZE,500,PORT)+ADDR[1]+data,1152),pack(SIZE,0))
        self.assertEqual(self.call(1,'rx',13,pack(b,0,SIZE,500),reply=1152,seq=8),pack(SIZE,0)+ADDR[0]+pack(PORT)+data)
        self.assertEqual(self.s.provider.sent,[1,0]);self.assertEqual(self.s.provider.received,[0,1])

    def test_pending_receive_cannot_be_replaced(self):
        _,b=self.open_pair();self.call(1,'rx',13,pack(b,0,SIZE,500),reply=1152,seq=8)
        with self.assertRaisesRegex(RuntimeError,'sequence'):self.call(1,'rx',13,pack(b,0,SIZE,500),reply=1152,seq=9)

    def test_wrong_destination_rejected_before_send(self):
        a,_=self.open_pair()
        with self.assertRaisesRegex(RuntimeError,'send request'):
            self.call(0,'tx',14,pack(a,0,SIZE,500,PORT)+ADDR[0]+bytes(SIZE),1152)
        self.assertEqual(self.s.provider.sent,[0,0])


class FakePine:
    def __init__(self):
        self.m={};self.writes=[];self.corrupt=False
        ctx,buf=CONTEXTS['interface'];self.buf=buf;self.mb=ctx+MB_OFFSET
        self.m.update({ctx+0x10:0x80001201,ctx+0x30:0x800,self.mb:1,self.mb+8:30,self.mb+16:64})
    def read(self,address):return self.m.get(address,0)
    def connection_is_pinned(self,epoch):return epoch==1
    def words(self,addresses):return tuple(self.m.get(a,0) for a in addresses)
    def block(self,addr,n):
        data=pack(*self.words(range(addr,addr+n,4)))
        return bytes([1])+data[1:] if self.corrupt and addr==self.buf else data
    def write_words(self,entries):
        entries=tuple(entries);self.writes.append(entries);self.m.update(entries)

class MailboxTests(unittest.TestCase):
    def setUp(self):
        self.p=FakePine();self.peer=object.__new__(Peer);self.peer.p=self.p;self.peer.epoch=1;self.peer.seen={};self.peer.pending_since={};self.peer.link_object=None;self.s=Service()

    def test_payload_published_before_ack_and_no_replay(self):
        self.peer.tick(0,self.s)
        self.assertEqual(len(self.p.writes),2);self.assertEqual(self.p.writes[-1],((self.p.mb+20,0),(self.p.mb+4,1)))
        self.assertTrue(all(self.p.buf<=a<self.p.buf+64 for a,_ in self.p.writes[0]))
        self.peer.tick(0,self.s);self.assertEqual(len(self.p.writes),2)

    def test_fault_stops_without_write(self):
        self.p.m[self.p.mb+24]=MASK
        with self.assertRaisesRegex(RuntimeError,'expired'):self.peer.tick(0,self.s)
        self.assertEqual(self.p.writes,[])

    def test_failed_readback_never_acks(self):
        self.p.corrupt=True
        with self.assertRaisesRegex(RuntimeError,'readback'):self.peer.tick(0,self.s)
        self.assertEqual(self.p.m.get(self.p.mb+4,0),0)

    def test_wrong_context_stops_without_write(self):
        self.p.m[CONTEXTS['interface'][0]+0x30]=0x400
        with self.assertRaisesRegex(RuntimeError,'context'):self.peer.tick(0,self.s)
        self.assertEqual(self.p.writes,[])

    def test_boot_sample_waits_for_native_object_without_writes(self):
        self.assertIsNone(self.peer.state(allow_boot=True))
        self.assertEqual(self.p.writes,[])
        obj=0x600000
        self.p.m.update({OBJ:obj,FLAGS:0x410,SOCKET:MASK,obj+0x5864:1,obj+0x5888:1})
        self.assertEqual(self.peer.state(allow_boot=True)['role'],1)
        self.assertEqual(self.peer.link_object,obj)
        self.p.m[OBJ]=0
        with self.assertRaisesRegex(RuntimeError,'unavailable'):
            self.peer.state(allow_boot=True)

    def test_boot_never_accepts_invalid_nonzero_object(self):
        self.p.m[OBJ]=0x123
        with self.assertRaisesRegex(RuntimeError,'unavailable'):
            self.peer.state(allow_boot=True)

    def test_live_object_replacement_is_rejected(self):
        self.p.m[OBJ]=0x600000
        self.peer.state(allow_boot=True)
        self.p.m[OBJ]=0x610000
        with self.assertRaisesRegex(RuntimeError,'changed'):
            self.peer.state(allow_boot=True)

    def test_role_dependent_rpc_is_deferred_during_boot(self):
        self.p.m[self.p.mb+8]=35
        self.peer.tick(0,self.s)
        self.assertEqual(self.p.writes,[])
        self.p.m[OBJ]=0x600000
        self.p.m[0x600000+0x5888]=0
        self.peer.tick(0,self.s)
        self.assertEqual(self.p.m[self.p.mb+4],1)


@unittest.skipUnless(os.environ.get('TC4LOAD_ELF'),'local qualified ELF required')
class StageTests(unittest.TestCase):
    def test_stages_only_shim_window_and_never_overwrites(self):
        original=Path(os.environ['TC4LOAD_ELF']);b=original.read_bytes();stub=shim_bytes()
        self.assertLessEqual(len(stub),END-ENTRY)
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'test.elf';stage(original,out);c=out.read_bytes()
            self.assertEqual(c[:OFFSET],b[:OFFSET]);self.assertEqual(c[OFFSET:OFFSET+len(stub)],stub);self.assertEqual(c[OFFSET+len(stub):],b[OFFSET+len(stub):])
            with self.assertRaises(FileExistsError):stage(original,out)
            self.assertEqual(original.read_bytes(),b)
