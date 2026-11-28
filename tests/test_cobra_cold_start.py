import hashlib
import struct
import unittest
from unittest.mock import patch
from arcade_profiles import EX, JP, ee_address as A
from engines.system2x6_frame_relay import STOCK_SCHEDULERS, TX, RX, CTX, FLAGS
from research.cobra_cold_start import ColdStart, MIRROR, ROLE_ANCHOR, MIRROR_ANCHOR, ready, snapshot
from tests.test_arcade_discovery import Client


class ColdClient(Client):
    def __init__(self, name, profile, role, counter=100):
        super().__init__(name,profile,role,status=0)
        d=profile.data_delta
        values={FLAGS:1, 0xc751c8:55, CTX:2, CTX+4:0x201, CTX+8:0, CTX+16:counter, CTX+32:TX+d+55,
                TX:int.from_bytes(profile.packet_header+(counter+1).to_bytes(2,'big'),'little'), TX+4:2,
                0xc741a8:1,0xc741ac:11,0x4873fc:1,0xc50fe4:786528,0x487400:0xffffffff,0xc50fc0:0}
        self.memory.update({A(k+d):v for k,v in values.items()})
        self.memory[A(ROLE_ANCHOR[profile.id])]=0x34420008
        self.memory[A(MIRROR_ANCHOR[profile.id])]=0xaf828edc
        self.writes=[];self.fail=False
    def call(self, data):
        if not data:return b''
        if data[0]==2:
            return b''.join(struct.pack('<I',self.read(addr)) for op,addr in struct.iter_unpack('<BI',data))
        for op,addr,value in struct.iter_unpack('<BII',data):
            assert op==6
            self.writes.append((addr,value));self.memory[addr]=value
        if self.fail:raise EOFError('ambiguous write reply')
        return b''


class ColdStartTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(STOCK_SCHEDULERS,{k:(a,hashlib.sha256(bytes(288)).hexdigest()) for k,(a,h) in STOCK_SCHEDULERS.items()}))
    def pair(self,profile=JP):return ColdClient('a',profile,0),ColdClient('b',profile,1)
    def test_exact_role_and_completion_only(self):
        for profile in (EX,JP):
            a,b=self.pair(profile);s=ColdStart((a,b),profile)
            self.assertIsNotNone(s.try_initialize());d=profile.data_delta
            self.assertEqual(a.writes,[(A(FLAGS+d),0x61)])
            self.assertEqual(b.writes,[(A(MIRROR[profile.id]),1),(A(FLAGS+d),0x69)])
            with self.assertRaisesRegex(RuntimeError,'already attempted'):s.try_initialize()
    def test_native_worker_and_rpc_busy_no_write(self):
        for offset,value in ((0xc741b0,1),(0xc74190,80),(0xc50fc0,1),(0x4873fc,0),(0xc741ac,0),(0xc751cc,4),(0xc75a00,1)):
            a,b=self.pair();b.memory[A(offset+JP.data_delta)]=value
            self.assertIsNone(ColdStart((a,b),JP).try_initialize());self.assertEqual(a.writes+b.writes,[])
    def test_wrong_role_and_already_started_no_write(self):
        for address,value in ((JP.selector,0),(FLAGS+JP.data_delta,0x69),(MIRROR[JP.id],1),(CTX+JP.data_delta,3)):
            a,b=self.pair();b.memory[A(address)]=value
            self.assertIsNone(ColdStart((a,b),JP).try_initialize());self.assertEqual(a.writes+b.writes,[])
    def test_bad_anchor_and_mixed_revision_no_write(self):
        a,b=self.pair();b.memory[A(MIRROR_ANCHOR[JP.id])]=0
        with self.assertRaisesRegex(RuntimeError,'anchors'):ColdStart((a,b),JP).try_initialize()
        b=ColdClient('b',EX,1)
        with self.assertRaises(RuntimeError):ColdStart((a,b),JP).try_initialize()
        self.assertEqual(a.writes+b.writes,[])
    def test_lost_write_reply_latches_no_retry(self):
        a,b=self.pair();b.fail=True;s=ColdStart((a,b),JP)
        with self.assertRaises(EOFError):s.try_initialize()
        self.assertEqual(a.writes,[]);self.assertEqual(len(b.writes),2)
        with self.assertRaises(RuntimeError):s.try_initialize()
        self.assertEqual(len(b.writes),2)
    def test_large_skew_waits(self):
        a,b=self.pair();b=ColdClient('b',JP,1,counter=250)
        self.assertIsNone(ColdStart((a,b),JP).try_initialize());self.assertFalse(a.writes or b.writes)
    def test_alias_and_paused_rejected(self):
        a,b=self.pair();b.endpoint=a.endpoint
        with self.assertRaises(ValueError):ColdStart((a,b),JP)
        b.endpoint='b';b.status=1
        with self.assertRaises(RuntimeError):ColdStart((a,b),JP).try_initialize()
        self.assertFalse(a.writes or b.writes)
