import struct
import unittest
from unittest.mock import Mock
from engines.system2x6_observe import PROFILES
from engines.system2x6_frame_relay import FrameRelay, encode, decode, commands, RX, FLAGS, CTX, check_receipt


class RelayTests(unittest.TestCase):
    def test_codec(self):
        p = b'U1\x00\x01\x02\x00\xff'
        w = encode(p)
        self.assertEqual(w, b'\0'+p+bytes([(1+sum(p))&255]))
        self.assertEqual(decode(w), w[1:])
        for invalid in (w[:-1]+bytes([w[-1]^1]), b'\x01'+w[1:], b'', b'\0XX'+w[3:]):
            with self.assertRaises(RuntimeError): decode(invalid)
    def test_lengths(self):
        self.assertEqual(len(encode(b'U1'+bytes(2043))),2047)
        for invalid in (b'U1',b'U1'+bytes(2044),b'XX'+bytes(5)):
            with self.assertRaises(RuntimeError): encode(invalid)
    def test_commands(self):
        self.assertEqual(list(struct.iter_unpack('<BII',commands(RX,b'12345678'))),[(6,0x80000000+RX,0x34333231),(6,0x80000004+RX,0x38373635)])
        with self.assertRaises(ValueError): commands(RX,b'123')
    def test_duplicate_endpoints(self):
        with self.assertRaises(RuntimeError): FrameRelay([Mock(endpoint='a'),Mock(endpoint='a')])
    def test_unconsumed_rx(self):
        a,b=Mock(endpoint='a'),Mock(endpoint='b');r=FrameRelay([a,b]);r.profile=PROFILES['CBR2'];r.inspect_pair=Mock(return_value=[({'rx_header':'55310000'},b''),({'rx_header':'00000000'},b'')]);step=Mock()
        with self.assertRaises(RuntimeError): r.exchange(step)
        a.call.assert_not_called();b.call.assert_not_called();step.assert_not_called()
    def test_pair_identity(self):
        r=FrameRelay([Mock(endpoint='a'),Mock(endpoint='b')]);r.inspect=Mock(side_effect=[({'identity':('a',)},b''),({'identity':('b',)},b'')])
        with self.assertRaises(RuntimeError): r.inspect_pair()
    def test_publication_and_consumption(self):
        a,b=Mock(endpoint='a'),Mock(endpoint='b');r=FrameRelay([a,b]);p=b'U1'+bytes(5);r.profile=PROFILES['CBR2'];before=[dict(revision='CBR2',rx_header='00000000',flags=f,frame_counter=0,expected=0,ack=0) for f in (1,9)];after=[dict(row,frame_counter=1,expected=1) for row in before]
        r.inspect_pair=Mock(side_effect=[list(zip(before,[p,p])),list(zip(after,[p,p]))]);r.inspect=Mock(side_effect=list(zip(before,[p,p])))
        for c,row in zip((a,b),before):
            c.block.side_effect=[bytes(8),decode(encode(p))];c.read.return_value=row['flags']|0x60
        step=Mock();r.exchange(step);step.assert_called_once()
        for c,row in zip((a,b),before):
            writes=list(struct.iter_unpack('<BII',c.call.call_args.args[0]));self.assertEqual(writes[-1],(6,0x80000000+FLAGS,row['flags']|0x60));self.assertEqual(writes[0][1],0x80000000+RX)

    def test_receipt_wrap_and_duplicate(self):
        check_receipt({'expected':255},{'expected':0,'ack':7},b'U1\x00\x00\x03\x07\xff')
        check_receipt({'expected':0},{'expected':0,'ack':7},b'U1\x00\x00\x03\x07\xff')
        for after in ({'expected':255,'ack':7},{'expected':0,'ack':8}):
            with self.assertRaises(RuntimeError):
                check_receipt({'expected':255},after,b'U1\x00\x00\x03\x07\xff')

    def test_bounded_pending_only(self):
        a,b=Mock(endpoint='a'),Mock(endpoint='b');r=FrameRelay([a,b]);counters=[65535,10];calls=[]
        for i,p in enumerate((a,b)):
            p.read.side_effect=lambda addr,i=i:counters[i]
        r.profile=PROFILES['CBR2'];r.identity=('nm00021','00000000','')
        r.observer.detect=Mock(return_value=(r.profile,r.identity,1))
        r.exchange=Mock(side_effect=lambda step:step())
        def advance(pending):
            calls.append(pending)
            if len(calls)==1:counters[0]=0
            else:counters[1]=11
        r.exchange_bounded(advance,2)
        self.assertEqual(calls,[(0,1),(1,)])
        r.exchange.assert_called_once()

    def test_bounded_timeout_latches(self):
        a,b=Mock(endpoint='a'),Mock(endpoint='b');r=FrameRelay([a,b]);a.read.return_value=b.read.return_value=0
        r.profile=PROFILES['CBR2'];r.identity=('nm00021','00000000','')
        r.observer.detect=Mock(return_value=(r.profile,r.identity,1))
        r._exchange=Mock(side_effect=lambda step:step())
        advance=Mock()
        with self.assertRaises(RuntimeError):r.exchange_bounded(advance,2)
        self.assertEqual(advance.call_count,2);self.assertTrue(r.failed)
        with self.assertRaises(RuntimeError):r.exchange_bounded(advance,2)
        r._exchange.assert_called_once()

    def test_multiple_cycles_latch(self):
        a,b=Mock(endpoint='a'),Mock(endpoint='b');r=FrameRelay([a,b]);a.read.side_effect=[0,0,2];b.read.side_effect=[0,0,1]
        r.profile=PROFILES['CBR2'];r.identity=('nm00021','00000000','')
        r.observer.detect=Mock(return_value=(r.profile,r.identity,1));r._exchange=Mock(side_effect=lambda step:step())
        with self.assertRaises(RuntimeError):r.exchange_bounded(Mock(),2)
        self.assertTrue(r.failed)

    def test_invalid_budget(self):
        r=FrameRelay([Mock(endpoint='a'),Mock(endpoint='b')]);r._exchange=Mock()
        for bad in (0,21,True,1.5):
            with self.assertRaises(RuntimeError):r.exchange_bounded(Mock(),bad)
        r._exchange.assert_not_called()

    def test_jp_codec(self):
        payload=b'J1'+bytes(5)
        self.assertEqual(decode(encode(payload,b'J1'),b'J1')[:-1],payload)
        with self.assertRaises(RuntimeError): encode(payload)
        with self.assertRaises(RuntimeError): decode(encode(payload,b'J1'))
        check_receipt({'expected':0},{'expected':1,'ack':0},payload,b'J1')

    def test_mixed_revision_rejected_without_writes(self):
        a,b=Mock(endpoint='a'),Mock(endpoint='b')
        r=FrameRelay([a,b])
        r.inspect=Mock(side_effect=[({'identity':('nm00021','0',''),'revision':'CBR1'},b'J1'),({'identity':('nm00021','0',''),'revision':'CBR2'},b'U1')])
        with self.assertRaisesRegex(RuntimeError,'mixed Cobra revisions'):
            r.exchange(Mock())
        a.call.assert_not_called()
        b.call.assert_not_called()
        self.assertTrue(r.failed)

    def test_jp_publication_addresses(self):
        a,b=Mock(endpoint='a'),Mock(endpoint='b')
        r=FrameRelay([a,b]);r.profile=PROFILES['CBR1']
        p=b'J1'+bytes(5)
        before=[dict(revision='CBR1',rx_header='00000000',flags=f,frame_counter=0,expected=0,ack=0) for f in (1,9)]
        after=[dict(row,frame_counter=1,expected=1) for row in before]
        r.inspect_pair=Mock(side_effect=[list(zip(before,[p,p])),list(zip(after,[p,p]))])
        r.inspect=Mock(side_effect=list(zip(before,[p,p])))
        for c,row in zip((a,b),before):
            c.block.side_effect=[bytes(8),decode(encode(p,b'J1'),b'J1')]
            c.read.return_value=row['flags']|0x60
        r.exchange(Mock())
        for c in (a,b):
            writes=list(struct.iter_unpack('<BII',c.call.call_args.args[0]))
            self.assertEqual(writes[0][1],0x80000000+RX+0x200)
            self.assertEqual(writes[-1][1],0x80000000+FLAGS+0x200)

    def test_failure_poison(self):
        r=FrameRelay([Mock(endpoint='a'),Mock(endpoint='b')]);r._exchange=Mock(side_effect=OSError('partial write'))
        with self.assertRaises(OSError):r.exchange(Mock())
        with self.assertRaises(RuntimeError):r.exchange(Mock())
        r._exchange.assert_called_once()

if __name__=='__main__': unittest.main()
