import hashlib
import struct
import unittest

from arcade_profiles import ee_address
from engines.system2x6_tc3 import BUILDS, NATIVE_GETTER, inspect_pair
from engines.system2x6_tc4 import DATAGRAM_BYTES, FrameAssembler, decode_data


class FakeCab:
    def __init__(self, endpoint, build):
        self.endpoint = endpoint
        self.identity = ('nm00012', build.crc, 'test')
        self.protocol = build.candidate(self.identity)
        self.mem = dict(self.protocol.signatures)
        self.mem.update({self.protocol.node['address']: NATIVE_GETTER,
                         ee_address(build.cabinet & ~3): 0,
                         self.protocol.memory['published_node']: 0,
                         ee_address(build.link_object): 2})
        group = bytearray()
        for seq in range(3):
            record = bytearray(492)
            record[1] = seq
            if seq == 0:
                record[3:5] = build.header
            record[491] = (1 + sum(record[2:491])) % 256
            group.extend(record)
        self.group = bytes(group)

    def info(self):
        return self.identity, 0

    def read(self, address):
        return self.mem[address]

    def block(self, address, size):
        assert address == self.protocol.memory['transmit_buffer']
        assert size == len(self.group)
        return self.group

    def call(self, *args):
        raise AssertionError('probe must not write')


class TC3Tests(unittest.TestCase):
    def test_all_regions_and_mutable_signature_separation(self):
        for build in BUILDS:
            with self.subTest(region=build.region):
                a, b = FakeCab('28011', build), FakeCab('28012', build)
                protocol, states = inspect_pair(a, b)
                self.assertEqual(states, (2, 2))
                self.assertNotIn(protocol.node['address'], dict(protocol.signatures))
                self.assertEqual(protocol.memory['receive_ring'],
                                 ee_address(build.link_object + 0x2e40))

    def test_mixed_regions(self):
        with self.assertRaisesRegex(RuntimeError, 'mismatch'):
            inspect_pair(FakeCab('28011', BUILDS[0]), FakeCab('28012', BUILDS[1]))

    def test_duplicate_endpoint(self):
        with self.assertRaisesRegex(RuntimeError, 'duplicate'):
            inspect_pair(FakeCab('28011', BUILDS[0]), FakeCab('28011', BUILDS[0]))

    def test_changed_signature(self):
        a, b = FakeCab('28011', BUILDS[0]), FakeCab('28012', BUILDS[0])
        a.mem[a.protocol.signatures[0][0]] ^= 1
        with self.assertRaisesRegex(RuntimeError, 'signature'):
            inspect_pair(a, b)

    def test_original_getter_required(self):
        a, b = FakeCab('28011', BUILDS[0]), FakeCab('28012', BUILDS[0])
        b.mem[b.protocol.node['address']] = 0x24020001
        with self.assertRaisesRegex(RuntimeError, 'getter'):
            inspect_pair(a, b)

    def test_single_cabinet_rejected(self):
        a, b = FakeCab('28011', BUILDS[0]), FakeCab('28012', BUILDS[0])
        b.mem[ee_address(BUILDS[0].cabinet & ~3)] = 1 << 16
        with self.assertRaisesRegex(RuntimeError, 'CABINET'):
            inspect_pair(a, b)

    def test_region_header_not_just_checksum(self):
        a, b = FakeCab('28011', BUILDS[0]), FakeCab('28012', BUILDS[0])
        data = bytearray(b.group)
        data[3:5] = b'E0'
        data[491] = (1 + sum(data[2:491])) % 256
        b.group = bytes(data)
        with self.assertRaisesRegex(RuntimeError, 'header'):
            inspect_pair(a, b)


def datagram(frame, index, flags, payload):
    raw = bytearray(DATAGRAM_BYTES)
    size = len(payload) + 16
    struct.pack_into('<7I', raw, 0, 64 + size, 0x1000, frame,
                     index << 16 | flags, 64, size, index)
    raw[64:64 + size] = payload + hashlib.md5(payload).digest()
    return bytes(raw)


class TC4Tests(unittest.TestCase):
    def test_single_and_multi_block(self):
        a = FrameAssembler()
        self.assertEqual(a.push(datagram(4, 0, 3, b'one')), (4, b'one'))
        self.assertIsNone(a.push(datagram(5, 0, 1, b'a' * 0x3f0)))
        self.assertEqual(a.push(datagram(5, 1, 2, b'b')),
                         (5, b'a' * 0x3f0 + b'b'))

    def test_bad_digest_resets(self):
        a = FrameAssembler()
        a.push(datagram(1, 0, 1, b'a'))
        bad = bytearray(datagram(1, 1, 2, b'b'))
        bad[64] ^= 1
        with self.assertRaisesRegex(ValueError, 'MD5'):
            a.push(bad)
        self.assertEqual(a.push(datagram(2, 0, 3, b'c')), (2, b'c'))

    def test_missing_block(self):
        a = FrameAssembler()
        a.push(datagram(1, 0, 1, b'a'))
        with self.assertRaisesRegex(ValueError, 'discontinuity'):
            a.push(datagram(1, 2, 2, b'c'))

    def test_wrong_frame(self):
        a = FrameAssembler()
        a.push(datagram(1, 0, 1, b'a'))
        with self.assertRaisesRegex(ValueError, 'discontinuity'):
            a.push(datagram(2, 1, 2, b'b'))

    def test_length_and_non_data(self):
        with self.assertRaisesRegex(ValueError, 'length'):
            decode_data(b'')
        raw = bytearray(datagram(1, 0, 3, b'a'))
        struct.pack_into('<I', raw, 4, 1)
        with self.assertRaisesRegex(ValueError, 'non-data'):
            decode_data(raw)

    def test_capacity(self):
        a = FrameAssembler()
        for i in range(10):
            a.push(datagram(1, i, 1 if i == 0 else 0, b'x' * 0x3f0))
        with self.assertRaisesRegex(ValueError, 'capacity'):
            a.push(datagram(1, 10, 2, b'x' * 0x3f0))


if __name__ == '__main__':
    unittest.main()
