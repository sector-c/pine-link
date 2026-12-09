import os
from pathlib import Path
import unittest
from arcade_profiles import EX,JP
from research.cobra_cold_window import Window


class Peer:
    def __init__(self,window):
        self.client=self;self.window=window;self.checks=0;self.status=1
        self.mem={};self.code=bytes(624)
    def check(self):self.checks+=1
    def info(self):return (('nm00021','00000000',''),self.status)
    def words(self,addresses):return tuple(self.mem.get(a-0x80000000,0) for a in addresses)
    def block(self,a,n):return self.code
    def load(self):
        self.mem.update(self.window.profile.signatures);self.code=self.window.original


class ColdTests(unittest.TestCase):
    def window(self,p=EX):
        start=0x259a98 if p is EX else 0x259c18
        return Window(p,start,start+624,b'\x01'*624)
    def test_unloaded_and_loaded_cold(self):
        w=self.window();p=Peer(w)
        self.assertFalse(w.observe(p)['loaded']);p.load();r=w.observe(p)
        self.assertTrue(r['loaded']);self.assertTrue(r['all_context_headers_zero']);self.assertFalse(r['installation_allowed'])
    def test_partial_and_active(self):
        w=self.window(JP);p=Peer(w);p.code=w.original
        self.assertTrue(w.observe(p)['partial']);p.load();p.mem[w.cold_addresses[4]]=1
        self.assertFalse(w.observe(p)['all_context_headers_zero'])
    def test_running_rejected(self):
        w=self.window();p=Peer(w);p.status=0
        with self.assertRaisesRegex(ValueError,'paused'):w.observe(p)
    def test_running_observation_explicitly_read_only(self):
        w=self.window();p=Peer(w);p.load();p.status=0
        row=w.observe(p,allow_running=True)
        self.assertEqual(row['status'],0);self.assertTrue(row['loaded']);self.assertFalse(row['installation_allowed'])
    def test_unstable_observation_rejected(self):
        w=self.window();p=Peer(w);p.load();reads=0
        def change(a,n):
            nonlocal reads
            reads+=1
            return w.original if reads==1 else bytes(624)
        p.block=change
        with self.assertRaisesRegex(ValueError,'observation changed'):w.observe(p)
    def test_layout(self):
        for profile in (EX,JP):
            w=self.window(profile);r=w.layout()
            self.assertGreaterEqual(r['code_budget'],360);self.assertEqual(r['code_budget']+r['metadata_bytes']+r['trailing_bytes'],624)
            self.assertEqual((w.start+r['code_budget'])%64,0)
            self.assertFalse(r['installation_allowed'])
    def test_originals(self):
        for rev,p in (('EX',EX),('JP',JP)):
            path=os.getenv('COBRA_'+rev+'_ELF')
            if not path:self.skipTest('both local original ELFs required')
            w=Window.from_elf(Path(path),p);self.assertEqual(len(w.original),624)
            self.assertEqual(w.layout()['footprint_bytes'],624)
