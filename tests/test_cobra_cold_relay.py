import unittest
from research.cobra_cold_relay_candidate import RX, receipt_kind

SOURCE=b'J1'+bytes(52)

class ColdReceiptTests(unittest.TestCase):
    def test_mode2_header_only_receipt(self):
        for role in (0,1):
            before={'mode':2,'good':0}
            after={'mode':2,'state':0x200+role*0x100,'rx_cursor':RX+7,'rx_header':0,'command':0,'good':1}
            self.assertEqual(receipt_kind(before,after,SOURCE,role),'startup')
            self.assertIsNone(receipt_kind(before,dict(after,rx_cursor=RX+52),SOURCE,role))
            self.assertIsNone(receipt_kind(before,dict(after,good=0),SOURCE,role))
            self.assertIsNone(receipt_kind(before,dict(after,good=2),SOURCE,role))
    def test_32nd_packet_dispatch_and_gameplay(self):
        after={'mode':3,'state':0x200,'rx_cursor':RX+52,'rx_header':0,'command':0,'good':32}
        self.assertEqual(receipt_kind({'mode':2,'good':31},after,SOURCE,0),'dispatch')
        self.assertEqual(receipt_kind({'mode':3,'good':32},dict(after,state=0x600),SOURCE,0),'dispatch')
        self.assertIsNone(receipt_kind({'mode':2,'good':1},dict(after,good=2),SOURCE,0))
    def test_incomplete_parser_and_wrong_role_rejected(self):
        before={'mode':2,'good':1}; after={'mode':2,'state':0x300,'rx_cursor':RX+7,'rx_header':0,'command':0,'good':2}
        for key,value in [('rx_header',0x314a),('rx_cursor',RX),('command',1),('state',0x302),('state',0x200)]:
            self.assertIsNone(receipt_kind(before,dict(after,**{key:value}),SOURCE,1))
