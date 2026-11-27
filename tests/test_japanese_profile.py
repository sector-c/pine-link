"""Regression coverage for the original Japanese standalone profile."""
import unittest
from pathlib import Path
from protocol_registry import scan
from pine_link import select_protocol
from engines.ee_ring_relay import RingRelay

ROOT = Path(__file__).resolve().parents[1] / 'protocols'
US = ('slus-20645', '7290669c', '1.00')
JP = ('slps-25290', '7281fd94', '1.00')


class JapaneseProfileTests(unittest.TestCase):
    def setUp(self):
        self.registry = scan(ROOT)
        self.assertFalse(self.registry.issues)
        self.us = self.registry.entries[US]
        self.jp = self.registry.entries[JP]

    def test_exact_identity_and_rejection(self):
        self.assertEqual(select_protocol((JP, 0), (JP, 0), self.registry)[0], self.jp)
        for a, b in ((US, JP), (JP, ('slps-25289', JP[1], JP[2])),
                     (('slps-25289', JP[1], JP[2]),)*2,
                     ((JP[0], '00000000', JP[2]),)*2):
            self.assertIsNone(select_protocol((a, 0), (b, 0), self.registry)[0])

    def test_static_relocation(self):
        self.assertEqual(dict(self.jp.memory), {
            'transmit_buffer': 0x01F05600, 'receive_ring': 0x01EFCD80,
            'producer_index': 0x0043B23C, 'consumer_index': 0x0043B240,
            'queued_count': 0x0043B244, 'readiness_state': 0x0043B234,
            'published_node': 0x0043B29C})
        self.assertEqual(self.jp.signatures, ((0x002387A8, 0xAF829300),
                         (0x00238E3C, 0xAF8392E0), (0x00234BA4, 0xAF8392C4)))
        self.assertEqual(self.jp.node['address'], 0x001D12F8)
        self.assertEqual(self.jp.node['original'], 0x3042003F)
        self.assertEqual(dict(self.jp.node['replacements']), {1: 0x24020001})
        self.assertEqual(self.jp.packet, self.us.packet)
        self.assertEqual(self.jp.engine, self.us.engine)

    def test_shared_record_format(self):
        engine = RingRelay(self.jp)
        packet = bytearray(492 * 3)
        for i in range(3):
            p = 492 * i
            packet[p+1] = i
            packet[p+20] = 0x55 + i
            packet[p+491] = (1 + sum(packet[p+2:p+491])) & 255
        self.assertTrue(engine.valid(packet))
        self.assertTrue(RingRelay(self.us).valid(packet))
        packet[492+20] ^= 1
        self.assertFalse(engine.valid(packet))
