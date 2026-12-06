"""Offline compiled guest / host contract and failure-injection tests."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from research.cobra_host_contract import Service, Dispatcher, Request, pack, align, address, MASK
from research.test_cobra_handoff_candidate import CPU, PROFILES


class Clock:
    t=0
    def __call__(self):return self.t


class Port:
    def __init__(self):
        self.row=Request(0,0,0,0,64,0,0);self.data=bytes(2112)
        self.writes=[];self.fail=None
    def guard(self):
        if self.fail=='guard':raise RuntimeError('lost lease')
    def record(self):return self.row
    def read(self,n):return self.data[:n]
    def publish(self,op,raw,send,reply):
        assert self.row.seq==self.row.ack
        self.row=Request(self.row.seq+1,self.row.ack,op,send,reply,0,0)
        self.data=raw.ljust(2112,b'\0')
    def write(self,data):
        self.writes.append('body');self.data=data+self.data[len(data):]
        if self.fail=='partial':raise OSError('uncertain write')
        if self.fail=='fault':self.row=Request(self.row.seq,self.row.ack,self.row.op,self.row.send,self.row.reply,0,MASK)
    def complete(self,seq):
        self.writes.append('ack');self.row=Request(seq,seq,self.row.op,self.row.send,self.row.reply,0,0)
        if self.fail=='ack':raise OSError('uncertain completion')


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.clock=Clock();self.s=Service(self.clock);self.d=Dispatcher(self.s,self.clock)
        self.ports={(r,l):Port() for r in (0,1) for l in ('tx','rx')}
    def req(self,r,l,op,raw=b'',reply=64):
        p=self.ports[r,l];p.publish(op,raw,align(len(raw)),reply)
        return self.d.tick(r,l,p),p
    def boot(self,r):
        for l,op,raw,reply in [('tx',0x1e,b'',64),('rx',0x20,pack(7),64),('rx',8,pack(256),1088),('rx',9,pack(1,8,4),64),('rx',0x32,pack(0),64),('rx',8,pack(256),1088),('rx',9,pack(1,8,4),64),('rx',9,pack(1,9,16),64),('rx',1,pack(0,0,8020,*([0]*14)),64),('rx',2,pack(r+1,-1),64)]:
            self.assertTrue(self.req(r,l,op,raw,reply)[0])
    def send(self,r,data):return self.req(r,'tx',14,pack(r+1,0,len(data),1000,8020)+address(1-r)+data)
    def receive(self,r,n):return self.req(r,'rx',13,pack(r+1,0,n,1000),align(28+n))
    def test_every_length(self):
        for r in (0,1):self.boot(r)
        for n in range(1,2048):
            for r in (0,1):
                data=bytes([r,n%256])*((n+1)//2);data=data[:n]
                self.assertTrue(self.send(r,data)[0]);ok,p=self.receive(1-r,2048)
                self.assertTrue(ok);self.assertEqual(p.data[:28+n],pack(n,0)+address(r)+pack(8020)+data)
                self.assertFalse(self.d.tick(1-r,'rx',p))
        self.assertEqual(self.s.sent,[2047,2047]);self.assertEqual(self.s.received,self.s.sent)
    def test_pending_timeout_and_late_packet(self):
        self.boot(0);self.boot(1)
        ok,p=self.receive(0,2048);self.assertFalse(ok)
        self.clock.t=.999;self.assertFalse(self.d.tick(0,'rx',p))
        self.clock.t=1;self.assertTrue(self.d.tick(0,'rx',p));self.assertEqual(p.data[:4],pack(-500))
        self.assertTrue(self.send(1,b'late')[0]);ok,p=self.receive(0,2048);self.assertTrue(ok);self.assertEqual(p.data[28:32],b'late')
    def test_pending_both_lanes(self):
        self.boot(0);self.boot(1)
        p=[self.receive(r,2048)[1] for r in (0,1)]
        self.send(0,b'a');self.send(1,b'b')
        for r in (0,1):self.assertTrue(self.d.tick(r,'rx',p[r]));self.assertEqual(p[r].data[28:29],b'ba'[r:r+1])
    def test_preopen_drop(self):
        self.boot(0);self.send(0,b'x');self.assertEqual(self.s.dropped,[1,0]);self.boot(1);self.assertFalse(self.receive(1,2048)[0])
    def test_partial_publication_retires(self):
        p=self.ports[0,'tx'];p.fail='partial'
        with self.assertRaises(OSError):self.req(0,'tx',0x1e)
        self.assertEqual(p.writes,['body']);self.assertTrue(self.d.retired)
        with self.assertRaises(RuntimeError):self.d.tick(0,'tx',p)
    def test_fault_during_publication_never_ack(self):
        p=self.ports[0,'tx'];p.fail='fault'
        with self.assertRaises(RuntimeError):self.req(0,'tx',0x1e)
        self.assertEqual(p.writes,['body']);self.assertTrue(self.d.retired)
    def test_uncertain_ack_never_retry(self):
        p=self.ports[0,'tx'];p.fail='ack'
        with self.assertRaises(OSError):self.req(0,'tx',0x1e)
        self.assertEqual(p.writes,['body','ack']);self.assertTrue(self.d.retired)
    def test_changed_pending_rejected(self):
        self.boot(0);self.boot(1);_,p=self.receive(0,2048);p.data=bytes(2112)
        with self.assertRaises(RuntimeError):self.d.tick(0,'rx',p)
        self.assertTrue(self.d.retired)
    def test_stale_and_gap_rejected(self):
        p=self.ports[0,'tx'];p.row=Request(3,2,0x1e,0,64,0,0)
        with self.assertRaises(RuntimeError):self.d.tick(0,'tx',p)
        self.assertTrue(self.d.retired)
    def test_unsupported_rejected(self):
        with self.assertRaises(RuntimeError):self.req(0,'rx',0x99)
        self.assertTrue(self.d.retired)


def build(rev):
    source=Path(__file__).with_name('cobra_handoff_retained.S')
    with tempfile.TemporaryDirectory() as td:
        obj=Path(td)/'a.o';raw=Path(td)/'a.bin'
        subprocess.run(['clang','-target','mipsel-linux-gnu','-march=mips3','-mabi=32','-mno-abicalls','-fno-pic',*(['-DCBR_JP'] if rev=='JP' else []),'-c',str(source),'-o',str(obj)],check=True)
        subprocess.run(['llvm-objcopy','-O','binary','--only-section=.text',str(obj),str(raw)],check=True)
        return raw.read_bytes()


class RetainedStop(Exception):pass


class RetainedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.codes={r:build(r) for r in PROFILES}
    def test_compiled_success(self):
        for rev,code in self.codes.items():
            self.assertEqual(len(code),460)
            for lane in (0,1):
                c=CPU(rev,code,lane);c.result=-544;c.ack_at=3
                self.assertEqual(c.run(),(-544)&MASK)
                self.assertEqual(c.events,['wait','sleep','sleep','sleep','signal'])
    def test_actual_compiled_request_to_dispatcher(self):
        for rev,code in self.codes.items():
            c=CPU(rev,code,0,0,64);c.r[5]=0x1e
            s=Service();d=Dispatcher(s);p=Port()
            p.record=lambda:Request(*(c.word(c.mb+i) for i in range(0,28,4)))
            def complete(seq):c.mem[c.mb+20]=0;c.mem[c.mb+4]=seq
            p.complete=complete
            old=c.call
            def call(addr):
                if c.calls[addr]=='sleep':d.tick(0,'tx',p);c.r[2]=0;c.events.append('sleep')
                else:old(addr)
            c.call=call
            self.assertEqual(c.run(),0);self.assertTrue(s.tx[0]);self.assertEqual(d.last[(0,'tx')],1)
            self.assertEqual(c.events,['wait','sleep','signal'])
    def test_timeout_retains_even_after_late_ack(self):
        for rev,code in self.codes.items():
            c=CPU(rev,code);c.ack_at=0;old=c.call;retained=[]
            def call(addr):
                if c.calls[addr]=='sleep' and c.word(c.mb+24):
                    c.mem[c.mb+4]=c.word(c.mb);retained.append(1);c.events.append('retained');c.r[2]=0
                    if len(retained)==3:raise RetainedStop
                else:old(addr)
            c.call=call
            with self.assertRaises(RetainedStop):c.run()
            self.assertEqual(c.sleeps,29999);self.assertNotIn('signal',c.events);self.assertEqual(c.word(c.mb+24),MASK)
    def test_sleep_failure_retains(self):
        for rev,code in self.codes.items():
            c=CPU(rev,code);c.sleep_error=True;c.ack_at=0;old=c.call
            def call(addr):
                if c.calls[addr]=='sleep' and c.word(c.mb+24):raise RetainedStop
                old(addr)
            c.call=call
            with self.assertRaises(RetainedStop):c.run()
            self.assertEqual(c.events,['wait','sleep']);self.assertEqual(c.word(c.mb+24),MASK)
