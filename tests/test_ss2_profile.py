import copy
import json
from pathlib import Path
import struct
import threading
import time
import unittest
from engines.ee_ss2_ring_relay import SS2RingRelay, IDENTITY, MEMORY, valid_group, SS2SessionUncertain
from protocol_registry import load
from pine_sol import W

PROFILE = Path(__file__).resolve().parents[1] / 'protocols' / 'ss2.u.protocol'


def group(counter=7):
    a = bytearray(984)
    for j, n in enumerate((120, 66)):
        pos = j * 492
        words = [716 if j == 0 else 13] + [0xffffffff] * (n-1)
        struct.pack_into('<III', a, pos, counter, j, sum(words) & 0xffffffff)
        struct.pack_into('<%dI' % n, a, pos+12, *words)
    return bytes(a)


class VM:
    def __init__(self, endpoint, idx=15):
        self.endpoint = endpoint
        self.identity = IDENTITY
        self.data = group()
        self.state = (idx, 0, 0)
        self.writes = []
        self.fail = False

    def info(self): return self.identity, 0

    def block(self, addr, n):
        if addr == MEMORY['transmit_buffer']: return self.data
        if addr == MEMORY['producer_index']: return struct.pack('<III', *self.state)
        raise AssertionError(addr)

    def call(self, data):
        if data[0] == 2:
            from engines.ee_ss2_ring_relay import SIGNATURES
            return struct.pack('<%dI' % len(SIGNATURES), *(w for _, w in SIGNATURES))
        self.writes.append(data)
        if self.fail: raise OSError('test transport failure')
        return b''


class SS2Tests(unittest.TestCase):
    def setUp(self):
        self.p = load(PROFILE)
        self.r = SS2RingRelay(self.p)
        self.a, self.b = VM('28011'), VM('28012')
        self.stop = threading.Event()

    def publish(self):
        return self.r.publish(self.a, self.b, None, self.stop, time.monotonic()+2)

    def test_profile(self):
        self.assertEqual(self.p.identity, IDENTITY)
        self.assertEqual(self.p.id, 'ss2.u')
        from engines.ee_ss2_ring_relay import load_profile
        for field, value in [('revision', dict(serial='SLUS-20243', crc='00000000', version='1.00')), ('memory', dict(json.loads(PROFILE.read_text())['memory'], receive_ring='0x00100000'))]:
            d = json.loads(PROFILE.read_text()); d[field] = value
            with self.assertRaises(ValueError): load_profile(PROFILE, d)

    def test_packet_checksum_and_padding(self):
        data = bytearray(group()); self.assertTrue(valid_group(data))
        data[-1] ^= 1; self.assertTrue(valid_group(data))
        data[504] ^= 1; self.assertFalse(valid_group(data))
        data = bytearray(group()); data[492] ^= 1; self.assertFalse(valid_group(data))
        self.assertFalse(valid_group(group()[:-1]))

    def test_wrap_and_count_last(self):
        self.assertEqual(self.publish()[0], 'groups')
        raw = self.b.writes[0]
        self.assertEqual(len(raw), 248*9)
        self.assertEqual(raw[:9], W(MEMORY['receive_ring']+15*492, 7))
        self.assertEqual(raw[123*9:124*9], W(MEMORY['receive_ring'], 7))
        self.assertEqual(raw[-18:], W(MEMORY['producer_index'], 1)+W(MEMORY['queued_count'], 2))

    def test_busy_invalid_duplicate_and_unsafe(self):
        self.b.state = (15, 1, 0); self.assertEqual(self.publish()[0], 'busy')
        self.b.state = (15, 0, 0)
        self.a.data = b'bad'; self.assertEqual(self.publish()[0], 'invalid')
        self.a.data = group()
        self.assertEqual(self.r.publish(self.a,self.b,group(),self.stop,time.monotonic()+2)[0], 'duplicate')
        self.b.state = (15, 0, 1)
        with self.assertRaises(RuntimeError): self.publish()
        self.b.state = (15, 0, 0); self.b.identity = ('other','00000000','1.00')
        with self.assertRaises(RuntimeError): self.publish()
        self.assertFalse(self.b.writes)

    def test_duplicate_endpoint(self):
        with self.assertRaises(RuntimeError): self.r.distinct(self.a,self.a)

    def test_uncertain_failure(self):
        self.b.fail = True
        with self.assertRaises(SS2SessionUncertain): self.r.run(self.a,self.b,self.stop,time.monotonic()+2)
        self.assertEqual(len(self.b.writes), 1)
        self.assertFalse(self.a.writes)
