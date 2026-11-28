import struct
import unittest
from unittest.mock import Mock
from engines.system2x6_frame_relay import FrameRelay, encode, decode, commands, RX, FLAGS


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
        a,b=Mock(endpoint='a'),Mock(endpoint='b');r=FrameRelay([a,b]);r.inspect_pair=Mock(return_value=[({'rx_header':'55310000'},b''),({'rx_header':'00000000'},b'')]);step=Mock()
        with self.assertRaises(RuntimeError): r.exchange(step)
        a.call.assert_not_called();b.call.assert_not_called();step.assert_not_called()
    def test_pair_identity(self):
        r=FrameRelay([Mock(endpoint='a'),Mock(endpoint='b')]);r.inspect=Mock(side_effect=[({'identity':('a',)},b''),({'identity':('b',)},b'')])
        with self.assertRaises(RuntimeError): r.inspect_pair()
    def test_publication_and_consumption(self):
        a,b=Mock(endpoint='a'),Mock(endpoint='b');r=FrameRelay([a,b]);p=b'U1'+bytes(5);before=[dict(rx_header='00000000',flags=f,frame_counter=0) for f in (1,129)];after=[dict(row,frame_counter=1) for row in before]
        r.inspect_pair=Mock(side_effect=[list(zip(before,[p,p])),list(zip(after,[p,p]))]);r.inspect=Mock(side_effect=list(zip(before,[p,p])))
        for c,row in zip((a,b),before):
            c.block.side_effect=[bytes(8),decode(encode(p))];c.read.return_value=row['flags']|0x60
        step=Mock();r.exchange(step);step.assert_called_once()
        for c,row in zip((a,b),before):
            writes=list(struct.iter_unpack('<BII',c.call.call_args.args[0]));self.assertEqual(writes[-1],(6,0x80000000+FLAGS,row['flags']|0x60));self.assertEqual(writes[0][1],0x80000000+RX)

if __name__=='__main__': unittest.main()
