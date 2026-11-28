import hashlib
import struct
import unittest
from unittest.mock import patch
from arcade_profiles import EX, JP, ee_address, identify
from arcade_discovery import select_arcade_pair, observe_pair, open_experimental_relay
from engines.system2x6_observe import ArcadeObserver, cli
from engines.system2x6_frame_relay import FrameRelay, STOCK_SCHEDULERS

META = ('nm00021', '00000000', '')


class Client:
    def __init__(self, endpoint, profile=EX, role=0, identity=META, status=1):
        self.endpoint = endpoint
        self.identity = identity
        self.status = status
        self.memory = {ee_address(a): w for a,w in profile.signatures}
        self.reads = []
        self.closed = False
        d = profile.data_delta
        self.memory.update({ee_address(profile.selector):role,
                            ee_address(0xc741bc+d):1 if role == 0 else 9,
                            ee_address(0xc741b0+d):0xffffffff,
                            ee_address(0xc741b4+d):0xffffffff,
                            ee_address(0xc741b8+d):0xffffffff,
                            ee_address(0xc751c0+d):0x75b170+d,
                            ee_address(0xc751c4+d):0x75a970+d,
                            ee_address(0xc751c8+d):8,
                            ee_address(0x75b970+d):3,
                            ee_address(0x75b174+d):3,
                            ee_address(0x75b170+d):0x3155})
    def info(self): return self.identity,self.status
    def read(self, addr):
        self.reads.append(addr)
        return self.memory.get(addr,0)
    def block(self, addr, size):
        return b''.join(struct.pack('<I',self.read(a)) for a in range(addr,addr+size,4))
    def call(self, *args): raise AssertionError('raw call/write not permitted in discovery')
    def close(self): self.closed=True


def decide(a,b):
    return select_arcade_pair(a,b,a.info(),b.info())


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        # Synthetic scheduler bytes; production hashes remain pinned to originals.
        fixture = {k: (a, hashlib.sha256(bytes(288)).hexdigest())
                   for k, (a, _) in STOCK_SCHEDULERS.items()}
        self.enterContext(patch.dict(STOCK_SCHEDULERS, fixture))
    def test_identical_metadata_distinct_revisions(self):
        self.assertIs(identify(Client('a',EX)), EX)
        self.assertIs(identify(Client('b',JP)), JP)
    def test_live_style_revision_mismatch(self):
        a,b=Client('a'),Client('b',JP,1)
        result=decide(a,b)
        self.assertIsNone(result.profile)
        self.assertIn('revision mismatch',result.message)
        self.assertNotIn(ee_address(EX.selector),a.reads)
        self.assertNotIn(ee_address(JP.selector),b.reads)
    def test_retail_no_arcade_reads(self):
        a,b=Client('a',identity=('slus-20645','7290669c','1.00')),Client('b',identity=('slus-20645','7290669c','1.00'))
        self.assertIsNone(decide(a,b));self.assertEqual(a.reads+b.reads,[])
    def test_mixed_platform_no_reads(self):
        a,b=Client('a'),Client('b',identity=('slus-20645','7290669c','1.00'))
        self.assertIsNone(decide(a,b).profile);self.assertEqual(a.reads+b.reads,[])
    def test_unknown_arcade_no_fallback(self):
        a,b=Client('a',identity=('nm00099','0','')),Client('b',identity=('nm00099','0',''))
        self.assertIsNone(decide(a,b).profile);self.assertEqual(a.reads+b.reads,[])
    def test_unknown_loaded_code(self):
        a,b=Client('a'),Client('b',role=1);a.memory[ee_address(EX.signatures[0][0])]=0
        self.assertIsNone(decide(a,b).profile)
    def test_ambiguous_profiles_rejected(self):
        with patch('arcade_profiles.PROFILES',(EX,EX)):
            with self.assertRaises(RuntimeError):identify(Client('a'))
    def test_missing_endpoint(self):
        a=Client('a');r=select_arcade_pair(a,None,a.info(),None)
        self.assertIsNone(r.profile);self.assertEqual(a.reads,[])
    def test_same_roles_rejected(self):
        self.assertIsNone(decide(Client('a'),Client('b')).profile)
    def test_duplicate_normalized_endpoints(self):
        a,b=Client('28011'),Client('028011',role=1)
        self.assertIsNone(decide(a,b).profile);self.assertEqual(a.reads+b.reads,[])
    def test_reverse_order_and_observer(self):
        a,b=Client('a',role=1),Client('b')
        d=decide(a,b);self.assertIs(d.profile,EX);self.assertEqual(d.order,(1,0))
        self.assertEqual(d.engine,'system2x6-observe-v1')
        self.assertEqual([r['selector'] for r in observe_pair(a,b,d)],[0,1])
    def test_jp_observer_uses_independent_data_map(self):
        a,b=Client('a',JP),Client('b',JP,1)
        d=decide(a,b);self.assertIs(d.profile,JP);self.assertIsNone(d.profile.relay_engine)
        self.assertEqual([r['tx_source'] for r in observe_pair(a,b,d)],[0x75b370]*2)
        self.assertNotIn(ee_address(0xc741c0),a.reads+b.reads)
    def test_changed_role_rejected(self):
        a,b=Client('a'),Client('b',role=1);d=decide(a,b);b.memory[ee_address(EX.selector)]=0
        with self.assertRaises(RuntimeError):observe_pair(a,b,d)
    def test_changed_metadata_during_identification(self):
        a=Client('a');old=a.info
        with patch.object(a,'info',side_effect=[old(),(META,0)]):
            with self.assertRaises(RuntimeError):identify(a)
    def test_experimental_factory_orders_and_preflights(self):
        a,b=Client('a',role=1),Client('b')
        relay=open_experimental_relay(a,b)
        self.assertIsInstance(relay,FrameRelay);self.assertEqual(relay.clients,(b,a))
    def test_experimental_factory_rejects_jp(self):
        with self.assertRaisesRegex(RuntimeError,'no qualified experimental relay'):
            open_experimental_relay(Client('a',JP),Client('b',JP,1))
    def test_experimental_factory_rejects_running(self):
        with self.assertRaises(RuntimeError):open_experimental_relay(Client('a',status=0),Client('b',role=1))
    def test_experimental_factory_rejects_missing_role_bit(self):
        a,b=Client('a'),Client('b',role=1);b.memory[ee_address(0xc741bc)]=1
        with self.assertRaises(RuntimeError):open_experimental_relay(a,b)
    def test_explicit_probe_auto_selects_jp(self):
        a=Client('a',JP)
        with patch.object(ArcadeObserver,'run') as run:
            self.assertEqual(cli(['a'],lambda _:a),0)
            run.assert_called_once()
        self.assertTrue(a.closed)
    def test_explicit_probe_mixed_rejected(self):
        a,b=Client('a'),Client('b',JP,1)
        with patch.object(ArcadeObserver,'run') as run:
            self.assertEqual(cli(['a','b'],lambda e: {'a':a,'b':b}[e]),1)
            run.assert_not_called()
        self.assertTrue(a.closed and b.closed)


if __name__ == '__main__': unittest.main()
