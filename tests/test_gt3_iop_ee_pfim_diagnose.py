"""Read-only original EE SIF packet-state decoder regression."""
import unittest
from research.gt3.iop_live_probe.ee_pfim_diagnose import CTRL,DATA,decode_client


class EEOriginalPfIMPacketTests(unittest.TestCase):
    def fixture(self, pkt=0x204ae1c0, rid=0x7413, rec=0x20006, packet_rid=0x7413):
        mapped=pkt&0x1fffffff
        return {CTRL:pkt,CTRL+4:rid,CTRL+0x24:0x000c4248,
                mapped+0x10:rec,mapped+0x18:packet_rid}

    def test_live_busy_packet_with_matching_id_and_flag(self):
        decoded=decode_client(self.fixture(), CTRL)
        self.assertTrue(decoded['packet_readable'])
        self.assertTrue(decoded['busy'])
        self.assertEqual(decoded['server'],'0xc4248')

    def test_live_recycled_packet_must_not_look_busy(self):
        decoded=decode_client(self.fixture(rec=0x20004), CTRL)
        self.assertFalse(decoded['busy'])

    def test_stale_rpc_id_must_not_look_busy(self):
        decoded=decode_client(self.fixture(packet_rid=0x7412),CTRL)
        self.assertFalse(decoded['busy'])

    def test_unmapped_packet_is_uncertain_not_idle(self):
        words=self.fixture()
        del words[0x4ae1c0+0x18]
        decoded=decode_client(words,CTRL)
        self.assertIsNone(decoded['busy'])

    def test_unbound_packet_is_idle_without_reading_guest(self):
        self.assertFalse(decode_client({DATA:0,DATA+4:0,DATA+0x24:0},DATA)['busy'])

if __name__=='__main__':
    unittest.main()
