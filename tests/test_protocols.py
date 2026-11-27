import copy
import json
import struct
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from protocol_registry import scan, load
from pine_link import select_protocol, supervise
from pine_client import parse_info, discover
from engines.ee_ring_relay import RingRelay
from engines.node_binding import NodeSession

PROFILE = Path(__file__).resolve().parents[1] / 'protocols' / 'tc3.u.protocol'

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.raw = json.loads(PROFILE.read_text()); self.p = load(PROFILE)
        self.engine = RingRelay(self.p); self.identity = self.p.identity
        self.m = self.p.memory; self.n = self.p.node
    def write(self, raw=None, name='game.protocol'):
        p = self.folder / name; p.write_text(json.dumps(self.raw if raw is None else raw)); return p
    def group(self, val=0):
        p=self.p.packet; size=p['record_bytes']; cs=p['checksum']; b=bytearray(size*p['records_per_group'])
        for i,seq in enumerate(p['sequence_values']):
            start=i*size; b[start+p['sequence_offset']]=seq; b[start+20]=val
            b[start+cs['offset']]=(cs['seed']+sum(b[start+cs['start']:start+cs['end_exclusive']]))%256
        return bytes(b)
    def endpoint(self,status=0):
        p=Mock(); p.info.return_value=(self.identity,status)
        memory=dict(self.p.signatures); memory[self.n['address']]=self.n['replacements'][1]
        memory.update({self.m['queued_count']:0,self.m['consumer_index']:63,self.m['readiness_state']:3,self.m['published_node']:1})
        p.read.side_effect=memory.__getitem__; p.block.return_value=self.group()
        def write(raw):
            for off in range(0,len(raw),9):
                op,a,v=struct.unpack_from('<BII',raw,off); self.assertEqual(op,6); memory[a]=v
        p.call.side_effect=write
        return p,memory
    def test_stock_profile(self):
        self.assertEqual(self.p.identity,('slus-20645','7290669c','1.00')); self.assertEqual(self.p.packet['record_bytes'],492)
    def test_empty_directory(self): self.assertFalse(scan(self.folder).entries)
    def test_missing_directory(self): self.assertTrue(scan(self.folder/'missing').issues)
    def test_runtime_new_title(self):
        self.write(); r=scan(self.folder); self.assertEqual(len(r.entries),1)
        new=copy.deepcopy(self.raw); new.update(id='example.synthetic',title='Synthetic fixture'); new['revision']['serial']='TEST-00001'; new['revision']['crc']='12345678'
        path=self.write(new,'second.protocol'); r=scan(self.folder)
        ident=('test-00001','12345678','1.00'); selected,_=select_protocol((ident,0),(ident,0),r)
        self.assertEqual(selected.id,'example.synthetic'); self.assertEqual(len(r.entries),2)
        path.unlink(); self.assertNotIn(ident,scan(self.folder).entries)
    def test_duplicate_identity(self):
        self.write(); new=copy.deepcopy(self.raw); new['id']='test.other'; self.write(new,'other.protocol')
        r=scan(self.folder); self.assertFalse(r.entries); self.assertEqual(len(r.issues),2)
    def test_duplicate_protocol_id(self):
        self.write(); new=copy.deepcopy(self.raw); new['revision']['crc']='12345678'; self.write(new,'other.protocol'); self.assertFalse(scan(self.folder).entries)
    def test_bad_json(self):
        (self.folder/'bad.protocol').write_text('{'); self.write(); r=scan(self.folder); self.assertEqual(len(r.entries),1); self.assertTrue(r.issues)
    def test_duplicate_json_key(self):
        p=self.folder/'bad.protocol'; p.write_text('{"id":1,"id":2}'); self.assertTrue(scan(self.folder).issues)
    def test_unsupported_engine(self):
        self.raw['engine']='arbitrary.module'; self.write(); self.assertFalse(scan(self.folder).entries)
    def test_out_of_bounds(self):
        self.raw['memory']['receive_ring']='0x01FFFFFC'; self.write(); self.assertFalse(scan(self.folder).entries)
    def test_overlapping_addresses(self):
        self.raw['memory']['queued_count']=self.raw['memory']['consumer_index']; self.write(); self.assertFalse(scan(self.folder).entries)
    def test_bad_checksum_config(self):
        self.raw['packet']['checksum']['offset']=2; self.write(); self.assertFalse(scan(self.folder).entries)
    def test_unknown_field(self):
        self.raw['execute']='anything'; self.write(); self.assertFalse(scan(self.folder).entries)
    def test_invalid_sequence(self):
        self.raw['packet']['sequence_values']=[0]; self.write(); self.assertFalse(scan(self.folder).entries)
    def test_data_immutable(self):
        with self.assertRaises(TypeError): self.p.memory['queued_count']=0
    def test_select(self):
        self.write(); r=scan(self.folder); a=(self.identity,0)
        self.assertIsNotNone(select_protocol(a,a,r)[0])
        for b in (None,(('unknown','12345678','1.00'),0),((self.identity[0],'12345678','1.00'),0),(self.identity,1)):
            self.assertIsNone(select_protocol(a,b,r)[0])
        self.assertIsNone(select_protocol((('unknown','12345678','1.00'),0),(('unknown','12345678','1.00'),0),r)[0])
    def test_mismatch_no_writes(self):
        self.write(); a=Mock(endpoint='a'); b=Mock(endpoint='b'); a.info.return_value=(self.identity,0); b.info.return_value=(('other','12345678','1.00'),0)
        with patch('pine_link.ENGINES') as engines:
            supervise(a,b,threading.Event(),time.monotonic()+.02,.005,self.folder)
        engines.__getitem__.assert_not_called(); a.call.assert_not_called(); b.call.assert_not_called()
    def test_supervisor_discovers_added_profile(self):
        a=Mock(endpoint='a'); b=Mock(endpoint='b'); a.info.return_value=b.info.return_value=(self.identity,0)
        shutdown=threading.Event(); calls=0
        def detect(p):
            nonlocal calls; calls+=1
            if calls==2: self.write()
            return p.info()
        e=Mock(); e.ready.return_value=True; e.run.side_effect=lambda *args:shutdown.set()
        with patch('pine_link.discover',side_effect=detect),patch.dict('pine_link.ENGINES',{'ee-ring-relay-v1':Mock(return_value=e)}):
            supervise(a,b,shutdown,time.monotonic()+.5,.005,self.folder)
        e.run.assert_called_once(); self.assertGreaterEqual(calls,4)
    def test_packet(self):
        b=bytearray(self.group()); self.assertTrue(self.engine.valid(b)); b[20]^=1; self.assertFalse(self.engine.valid(b)); self.assertFalse(self.engine.valid(b[:-1]))
    def test_ready(self):
        a,_=self.endpoint(); b,_=self.endpoint(); a.block.side_effect=b.block.side_effect=[self.group(),self.group(2)]
        with patch('engines.ee_ring_relay.time.sleep'): self.assertTrue(self.engine.ready(a,b))
    def test_static_not_ready(self):
        a,_=self.endpoint(); b,_=self.endpoint()
        with patch('engines.ee_ring_relay.time.sleep'): self.assertFalse(self.engine.ready(a,b))
    def test_signature_mismatch(self):
        p,m=self.endpoint(); m[self.p.signatures[0][0]]=0
        with self.assertRaises(RuntimeError): self.engine.check(p)
        p.call.assert_not_called()
    def test_restore_paused(self):
        p,m=self.endpoint(1); NodeSession(self.p, (Mock(endpoint="a"), Mock(endpoint="b")), self.engine.check).restore_one(p,self.n["replacements"][1]); self.assertEqual(m[self.n['address']],self.n['original'])
    def test_restore_changed_game(self):
        p,_=self.endpoint(); p.info.return_value=(('different','12345678','1.00'),0)
        with self.assertRaises(RuntimeError): NodeSession(self.p, (Mock(endpoint="a"), Mock(endpoint="b")), self.engine.check).restore_one(p,self.n["replacements"][1])
        p.call.assert_not_called()
    def test_restore_unknown_word(self):
        p,m=self.endpoint(); m[self.n['address']]=0x1234
        with self.assertRaises(RuntimeError): NodeSession(self.p, (Mock(endpoint="a"), Mock(endpoint="b")), self.engine.check).restore_one(p,self.n["replacements"][1])
        p.call.assert_not_called()
    def test_publish_wrap_and_order(self):
        a,_=self.endpoint(); b,_=self.endpoint(); stop=threading.Event(); writes=[]
        def capture(raw):
            writes.extend(struct.iter_unpack('<BII',raw)); stop.set()
        b.call.side_effect=capture; result=self.engine.relay(a,b,time.monotonic()+1,'test',stop)
        size=self.p.packet['record_bytes']; ring=self.m['receive_ring']
        self.assertEqual(result['groups'],1); self.assertEqual(writes[0][1],ring+63*size); self.assertEqual(writes[size//4][1],ring)
        self.assertEqual(writes[-2:],[(6,self.m['producer_index'],2),(6,self.m['queued_count'],3)])
    def test_changed_identity_refuses_publish(self):
        a,_=self.endpoint(); b,_=self.endpoint(); b.info.side_effect=[(self.identity,0),(('other','12345678','1.00'),0)]
        with self.assertRaises(RuntimeError): self.engine.relay(a,b,time.monotonic()+1,'test',threading.Event())
        b.call.assert_not_called()
    def test_metadata(self):
        raw=b''.join(struct.pack('<I',len(s)+1)+s.encode()+b'\0' for s in self.identity)+struct.pack('<I',0)
        self.assertEqual(parse_info(raw),(self.identity,0))
        with self.assertRaises(RuntimeError): parse_info(raw[:-1])
    def test_disconnected(self):
        p=Mock(); p.info.side_effect=ConnectionRefusedError(); self.assertIsNone(discover(p))

if __name__=='__main__': unittest.main()
