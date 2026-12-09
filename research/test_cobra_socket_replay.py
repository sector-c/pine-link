"""Exact original Cobra wrapper replay; requires locally supplied original ELFs."""
import os
from pathlib import Path
import unittest
from research.cobra_socket_replay import machine, OfflinePair


@unittest.skipUnless(all(os.getenv('COBRA_'+r+'_ELF') for r in ('EX','JP')), 'both originals required')
class OriginalTests(unittest.TestCase):
    def paths(self):
        for rev in ('EX','JP'):
            yield rev,Path(os.environ['COBRA_'+rev+'_ELF'])

    def test_create_open_close(self):
        for rev,path in self.paths():
            for role in (0,1):
                a=machine(path,rev,OfflinePair(),role)
                self.assertEqual(a.create(),role+1)
                self.assertEqual(a.close(),0)
                self.assertEqual(a.fixture.log,[(1,128,64),(2,64,64),(3,64,64)])
                self.assertEqual(a.fixture.state,'closed')

    def test_create_failure_does_not_open_or_close(self):
        for rev,path in self.paths():
            a=machine(path,rev,OfflinePair(),0,fail=1)
            self.assertEqual(a.create(),-1)
            self.assertEqual(a.fixture.log,[(1,128,64)])
            self.assertEqual(a.fixture.state,'new')

    def test_open_failure_closes_handle(self):
        for rev,path in self.paths():
            a=machine(path,rev,OfflinePair(),0,fail=2)
            self.assertEqual(a.create(),-1)
            self.assertEqual(a.fixture.log,[(1,128,64),(2,64,64),(3,64,64)])
            self.assertEqual(a.fixture.state,'closed')

    def test_every_positive_send_length_both_directions(self):
        for rev,path in self.paths():
            q=OfflinePair(); a,b=[machine(path,rev,q,i) for i in (0,1)]
            self.assertEqual((a.create(),b.create()),(1,2))
            for n in range(1,2048):
                for src,dst in ((a,b),(b,a)):
                    data=bytes([n%256,src.fixture.role])*((n+1)//2);data=data[:n]
                    self.assertEqual(src.send(data),n)
                    self.assertEqual(dst.receive(),data)
            self.assertEqual(q.sent,[2047,2047]);self.assertEqual(q.received,q.sent)
            self.assertEqual(a.close(),0);self.assertEqual(b.close(),0)

    def test_every_positive_receive_capacity(self):
        for rev,path in self.paths():
            q=OfflinePair();a,b=[machine(path,rev,q,i) for i in (0,1)]
            a.create();b.create()
            for n in range(1,2049):
                a.send(b'x');self.assertEqual(b.receive(n),b'x')
            self.assertEqual(b.fixture.log[-1],(0xd,64,2112))

    def test_native_staging_checksum_and_timeout_gate(self):
        for rev,path in self.paths():
            q=OfflinePair();a,b=[machine(path,rev,q,i) for i in (0,1)]
            for cpu in (a,b):
                self.assertEqual(cpu.tx_start(),0);self.assertGreater(cpu.create(),0)
            for n in (0,1,63,64,1023,2045):
                for src,dst in ((a,b),(b,a)):
                    data=bytes([n%256])*n
                    self.assertEqual(src.native_send(data),0x23)
                    self.assertEqual(dst.native_receive(),(0x13,b'\0'+data+bytes([(1+sum(data))&255]),0))
            self.assertEqual(a.native_send(b'blocked',10),3)
            self.assertEqual(q.sent,[6,6])
            for cpu in (a,b):
                self.assertEqual(cpu.close(),0);self.assertEqual(cpu.post_close(),0);self.assertEqual(cpu.tx_stop(),0)
