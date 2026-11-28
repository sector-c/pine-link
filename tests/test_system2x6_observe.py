import struct
import unittest
from unittest.mock import patch
from engines.system2x6_observe import ArcadeObserver, SIGNATURES, JP_SIGNATURES, PROFILES, ee_address, cli


class FakePine:
    def __init__(self, endpoint='a', identity=('nm00021','00000000','1.00'), revision='CBR2'):
        self.endpoint = endpoint
        self.identity = identity
        self.status = 0
        self.memory = {ee_address(a): w for a,w in PROFILES[revision].signatures}
        self.reads = []
        self.closed = False
    def info(self): return self.identity, self.status
    def read(self, addr):
        self.reads.append(addr)
        return self.memory[addr]
    def block(self, addr, size):
        self.reads.append(addr)
        return bytes(size)
    def call(self, *args): raise AssertionError('unexpected raw PINE call')
    def close(self): self.closed = True


class ObserverTests(unittest.TestCase):
    def test_memory_model(self):
        self.assertEqual(ee_address(0x07fffffc), 0x87fffffc)
        for addr,size in [(0x08000000,4),(0x07fffffc,8),(0x80000000,4),(1,4),(0,0),(-4,4),(0,2),(True,4)]:
            with self.subTest(addr=addr,size=size), self.assertRaises(ValueError):
                ee_address(addr,size)
    def test_sample(self):
        p=FakePine(); result=ArcadeObserver().sample(p)
        self.assertEqual(len(result['buffer_sha256']),3)
        self.assertFalse(result['coherent_snapshot'])
        self.assertTrue(all(0x80000000<=a<0x88000000 for a in p.reads))
    def test_jp_sample(self):
        p=FakePine(revision='CBR1'); result=ArcadeObserver().sample(p)
        self.assertEqual(result['revision'],'CBR1')
        self.assertIn(ee_address(0xc743c0),p.reads)
        self.assertNotIn(ee_address(0xc741c0),p.reads)

    def test_revision_independent_of_language(self):
        for revision,language_addr in [('CBR1',0xcf5028),('CBR2',0xcf4e28)]:
            for language in (0,1):
                p=FakePine(revision=revision)
                p.memory[ee_address(language_addr)]=language<<8
                profile,_,_=ArcadeObserver().detect(p)
                self.assertEqual(profile.revision,revision)
                self.assertNotIn(ee_address(language_addr),p.reads)

    def test_mixed_revision_pair(self):
        a,b=FakePine('a',revision='CBR1'),FakePine('b',revision='CBR2')
        with self.assertRaisesRegex(RuntimeError,'revision or metadata mismatch'):
            ArcadeObserver().run([a,b],1,.1)
        self.assertNotIn(ee_address(0xc743c0),a.reads)
        self.assertNotIn(ee_address(0xc741c0),b.reads)

    def test_jp_wrong_header_signature(self):
        p=FakePine(revision='CBR1')
        p.memory[ee_address(0x551770)]=0x3155
        with self.assertRaises(RuntimeError): ArcadeObserver().sample(p)
        self.assertNotIn(ee_address(0xc743c0),p.reads)

    def test_bad_signature(self):
        p=FakePine(); p.memory[ee_address(SIGNATURES[-1][0])]=0
        with self.assertRaises(RuntimeError): ArcadeObserver().sample(p)
        self.assertNotIn(ee_address(0xc741c0),p.reads)
    def test_wrong_game(self):
        p=FakePine(identity=('slus-20645','7290669c','1.00'))
        with self.assertRaises(RuntimeError): ArcadeObserver().sample(p)
        self.assertFalse(p.reads)
    def test_status_change(self):
        p=FakePine(); old=p.block
        def block(addr,size):
            p.status=1; return old(addr,size)
        p.block=block
        with self.assertRaises(RuntimeError): ArcadeObserver().sample(p)
    def test_duplicate_endpoint(self):
        with self.assertRaises(ValueError): ArcadeObserver().run([FakePine(),FakePine()],1,.1)
    def test_mismatch_pair(self):
        a,b=FakePine('a'),FakePine('b',('nm00021','12345678','1.00'))
        with self.assertRaises(RuntimeError): ArcadeObserver().run([a,b],1,.1)
    def test_short_read(self):
        p=FakePine(); p.block=lambda a,n: b''
        with self.assertRaises(RuntimeError): ArcadeObserver().sample(p)
    def test_cli_closes_on_failure(self):
        p=FakePine(identity=('bad','0','0'))
        self.assertEqual(cli(['a'],lambda _:p),1)
        self.assertTrue(p.closed)
    def test_bounded_pair(self):
        rows=[]
        with patch('engines.system2x6_observe.time.sleep'), patch('engines.system2x6_observe.time.monotonic',side_effect=[0,0,.1,1]):
            ArcadeObserver().run([FakePine('a'),FakePine('b')],.5,.1,rows.append)
        self.assertEqual(len(rows),1)


if __name__ == '__main__': unittest.main()
