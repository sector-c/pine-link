import struct
import unittest
from unittest.mock import patch
from engines.ee_ss2_ring_relay import MEMORY, IDENTITY
from protocol_registry import load
from tests.test_ss2_profile import VM, group, PROFILE
from tools.ss2_preflight import inspect_pair, main


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.profile = load(PROFILE)
        self.a, self.b = VM('28011'), VM('28012')

    def advance(self, _):
        for vm in (self.a, self.b):
            vm.data = group(struct.unpack_from('<I', vm.data)[0] + 1)

    def test_changing_packets_no_writes(self):
        r = inspect_pair(self.a, self.b, self.profile, 3, sleep=self.advance)
        self.assertTrue(r['ready'])
        self.assertEqual([p['distinct_counters'] for p in r['endpoints']], [3,3])
        self.assertFalse(self.a.writes or self.b.writes)

    def test_same_counter_changing_payload_is_activity(self):
        def change(_):
            for vm in (self.a, self.b):
                data = bytearray(vm.data)
                word = struct.unpack_from('<I', data, 16)[0]
                total = struct.unpack_from('<I', data, 8)[0]
                struct.pack_into('<I', data, 16, (word+1)&0xffffffff)
                struct.pack_into('<I', data, 8, (total+1)&0xffffffff)
                vm.data = bytes(data)
        r = inspect_pair(self.a,self.b,self.profile,3,sleep=change)
        self.assertTrue(r['ready'])
        self.assertEqual([p['distinct_counters'] for p in r['endpoints']], [1,1])
        self.assertEqual([p['distinct_messages'] for p in r['endpoints']], [3,3])

    def test_padding_changes_alone_not_activity(self):
        def change(_):
            for vm in (self.a, self.b):
                data = bytearray(vm.data); data[-1] ^= 1; vm.data = bytes(data)
        r = inspect_pair(self.a,self.b,self.profile,3,sleep=change)
        self.assertFalse(r['ready'])

    def test_static_or_invalid_not_ready(self):
        self.b.data = b'bad'
        r = inspect_pair(self.a, self.b, self.profile, 2, sleep=lambda _:None)
        self.assertFalse(r['ready'])
        self.assertEqual(r['endpoints'][1]['invalid'], 2)
        self.assertEqual(r['endpoints'][0]['distinct_counters'], 1)

    def test_busy_not_ready(self):
        self.b.state = (15, 1, 0)
        r = inspect_pair(self.a, self.b, self.profile, 2, sleep=self.advance)
        self.assertFalse(r['ready'])
        self.assertEqual(r['endpoints'][1]['nonempty_queue'], 2)

    def test_identity_and_connected_guard(self):
        self.b.identity = ('other','00000000','1.00')
        with self.assertRaises(RuntimeError): inspect_pair(self.a,self.b,self.profile,2)
        self.b.identity = IDENTITY; self.b.state = (0,0,1)
        with self.assertRaises(RuntimeError): inspect_pair(self.a,self.b,self.profile,2)
        self.assertFalse(self.a.writes or self.b.writes)

    def test_torn_sample(self):
        original = self.a.block
        counter = 0
        def block(addr,n):
            nonlocal counter
            if addr == MEMORY['transmit_buffer']:
                counter += 1
                return group(counter)
            return original(addr,n)
        self.a.block = block
        r = inspect_pair(self.a,self.b,self.profile,2,sleep=self.advance)
        self.assertFalse(r['ready'])
        self.assertEqual(r['endpoints'][0]['unstable'],2)

    def test_duplicate_and_invalid_budget(self):
        with self.assertRaises(RuntimeError): inspect_pair(self.a,self.a,self.profile,2)
        with self.assertRaises(ValueError): inspect_pair(self.a,self.b,self.profile,1)
        with self.assertRaises(ValueError): inspect_pair(self.a,self.b,self.profile,2,float('nan'))

    def test_cli_closes_both_on_error(self):
        self.a.close = lambda: setattr(self.a, 'closed', True)
        self.b.close = lambda: setattr(self.b, 'closed', True)
        self.b.identity = ('other','00000000','1.00')
        with patch('builtins.print'):
            self.assertEqual(main(['28011','28012'], client_factory=lambda ep: self.a if ep=='28011' else self.b),1)
        self.assertTrue(self.a.closed and self.b.closed)
