"""Verify the experimental TCII profile uses the established TC3 relay contract."""
import unittest
from pathlib import Path
from protocol_registry import scan
from pine_link import select_protocol
from engines.ee_ring_relay import RingRelay

ROOT = Path(__file__).resolve().parents[1] / 'protocols'
TC2 = ('slus-20219', 'd5d560ff', '1.00')
TC3 = ('slus-20645', '7290669c', '1.00')


class TC2ProfileTests(unittest.TestCase):
    def setUp(self):
        self.registry = scan(ROOT)
        self.assertFalse(self.registry.issues)
        self.tc2 = self.registry.entries[TC2]
        self.tc3 = self.registry.entries[TC3]

    def test_exact_identity_and_rejection(self):
        self.assertEqual(select_protocol((TC2, 0), (TC2, 0), self.registry)[0], self.tc2)
        wrong_crc = (TC2[0], '00000000', TC2[2])
        for a, b in ((TC2, TC3), (TC2, wrong_crc), (wrong_crc, wrong_crc)):
            self.assertIsNone(select_protocol((a, 0), (b, 0), self.registry)[0])

    def test_verified_addresses_and_binding(self):
        self.assertEqual(dict(self.tc2.memory), {
            'transmit_buffer': 0x01A18E40, 'receive_ring': 0x01A1A940,
            'producer_index': 0x00481A48, 'consumer_index': 0x00481A4C,
            'queued_count': 0x00481A50, 'readiness_state': 0x019C8BF8,
            'published_node': 0x00481A94})
        self.assertEqual(self.tc2.signatures, ((0x00214E10, 0xAF82D7D8),
            (0x00214D20, 0xAF82D7DC), (0x002152F0, 0xAF82D824),
            (0x001AED88, 0xAE020000), (0x0021548C, 0xA0470000)))
        self.assertEqual(self.tc2.node['address'], 0x002AB454)
        self.assertEqual(self.tc2.node['original'], 0x3042003F)
        self.assertEqual(dict(self.tc2.node['replacements']), {1: 0x24020001})
        self.assertEqual(self.tc2.engine, self.tc3.engine)
        self.assertEqual(self.tc2.packet, self.tc3.packet)

    def test_shared_packet_validation(self):
        packet = bytearray(3 * 492)
        for i in range(3):
            start = i * 492
            packet[start+1] = i
            packet[start+20] = 20+i
            packet[start+491] = (1 + sum(packet[start+2:start+491])) & 255
        self.assertTrue(RingRelay(self.tc2).valid(packet))
        self.assertTrue(RingRelay(self.tc3).valid(packet))
        packet[512] ^= 1
        self.assertFalse(RingRelay(self.tc2).valid(packet))
