import struct
import unittest
from arcade_profiles import EX, JP, ee_address
from engines.system2x6_frame_relay import RX
from research.cobra_continuous_contract import CLOCK_ROLE_MIRROR, publication, verify_dispatch


def fixture(profile=JP, counter=65535, follower=False):
    source = profile.packet_header + b'\xff\xff\x03\x21\xff\x44\0\0\0'
    before = dict(counter=counter, expected=255)
    after = dict(counter=(counter+1)&65535, mode=3, state=0x700 if follower else 0x600,
                 rx_header=0xffff0000, command=0, rx_cursor=RX+profile.data_delta+len(source)-2,
                 ack=0x21, expected=0)
    return before, after, source


class ContinuousContractTests(unittest.TestCase):
    def test_header_is_last_and_padding_preserved(self):
        for profile in (EX,JP):
            _,_,source=fixture(profile)
            tail=b'\x11\x22\x33\x44'
            ops=list(struct.iter_unpack('<BII',publication(profile,source,tail)))
            rx=ee_address(RX+profile.data_delta)
            self.assertEqual(ops[-1][1],rx)
            self.assertEqual([x[1] for x in ops[:-1]],[rx+4,rx+8])
            self.assertEqual(ops[-1][2].to_bytes(4,'little'),source[:4])
            self.assertEqual(ops[-2][2].to_bytes(4,'little'),source[8:]+bytes([(1+sum(source))&255]))
            short=source[:-4]+b'\0'*3
            ops=list(struct.iter_unpack('<BII',publication(profile,short,tail)))
            self.assertEqual(ops[-2][2].to_bytes(4,'little')[-1:],tail[-1:])
    def test_native_dispatch_and_rollover(self):
        for profile in (EX,JP):
            a,b,s=fixture(profile)
            self.assertEqual(verify_dispatch(profile,a,b,s)['advance'],1)
    def test_early_header_clear_not_receipt(self):
        a,b,s=fixture()
        for field,value in [('rx_cursor',RX+JP.data_delta),('command',0x40),('rx_header',0x314a),('state',0x602),('ack',0),('expected',255),('mode',2)]:
            with self.subTest(field=field),self.assertRaises(RuntimeError):verify_dispatch(JP,a,dict(b,**{field:value}),s)
    def test_late_observation_rejected(self):
        a,b,s=fixture()
        with self.assertRaisesRegex(RuntimeError,'uncertain'):verify_dispatch(JP,a,dict(b,counter=1),s)
    def test_explicit_follower_rebase(self):
        a,b,s=fixture(counter=1,follower=True)
        b['counter']=0
        with self.assertRaises(RuntimeError):verify_dispatch(JP,a,b,s,follower=True)
        self.assertTrue(verify_dispatch(JP,a,b,s,follower=True,allow_clock_rebase=True)['native_rebase'])
        with self.assertRaises(RuntimeError):verify_dispatch(JP,a,dict(b,counter=7),s,follower=True,allow_clock_rebase=True)
    def test_invalid_peer_sequence_and_tail(self):
        a,b,s=fixture()
        with self.assertRaisesRegex(RuntimeError,'sequence'):verify_dispatch(JP,a,b,s[:6]+b'\x05'+s[7:])
        with self.assertRaises(RuntimeError):publication(JP,s[:-1]+b'\x01',b'\0'*4)
        with self.assertRaises(RuntimeError):publication(JP,s,b'\0'*3)
    def test_mirror_maps(self):
        self.assertEqual(CLOCK_ROLE_MIRROR,{EX.id:0x59adcc,JP.id:0x59afcc})
