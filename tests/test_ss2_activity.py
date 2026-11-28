"""Readiness and deduplication use native meaningful content, not unused padding."""
import struct
import threading
import time
import unittest
from unittest.mock import patch
from engines.ee_ss2_ring_relay import MEMORY, SS2RingRelay, message_key
from protocol_registry import load
from tests.test_ss2_profile import VM, group, PROFILE


def payload_changed(data):
    result=bytearray(data)
    for offset in (8, 16):
        value=struct.unpack_from('<I',result,offset)[0]
        struct.pack_into('<I',result,offset,(value+1)&0xffffffff)
    return bytes(result)


class ActivityTests(unittest.TestCase):
    def setUp(self):
        self.engine=SS2RingRelay(load(PROFILE))
        self.a,self.b=VM('28011'),VM('28012')
        self.stop=threading.Event()

    def ready_with(self, change):
        with patch('engines.ee_ss2_ring_relay.time.sleep',side_effect=lambda _:change()):
            result=self.engine.ready(self.a,self.b)
        self.assertFalse(self.a.writes or self.b.writes)
        return result

    def test_padding_only_cannot_attach(self):
        def change():
            for p in (self.a,self.b): p.data=p.data[:-1]+b'\x01'
        self.assertFalse(self.ready_with(change))

    def test_constant_counter_can_attach(self):
        def change():
            for p in (self.a,self.b): p.data=payload_changed(p.data)
        self.assertTrue(self.ready_with(change))

    def test_ready_rechecks_queue(self):
        def change():
            for p in (self.a,self.b): p.data=payload_changed(p.data)
            self.b.state=(15,1,0)
        self.assertFalse(self.ready_with(change))

    def test_ready_rechecks_identity(self):
        def change():
            self.b.identity=('other','00000000','1.00')
        with self.assertRaises(RuntimeError): self.ready_with(change)
        self.assertFalse(self.a.writes or self.b.writes)

    def test_torn_sample_cannot_attach(self):
        old=self.a.block
        def block(addr,n):
            if addr==MEMORY['transmit_buffer']:
                self.a.data=payload_changed(self.a.data)
            return old(addr,n)
        self.a.block=block
        self.assertFalse(self.ready_with(lambda:None))

    def test_padding_only_not_republished(self):
        original=self.a.data
        self.a.data=original[:-1]+b'\x01'
        self.assertEqual(message_key(original),message_key(self.a.data))
        result,last=self.engine.publish(self.a,self.b,original,self.stop,time.monotonic()+2)
        self.assertEqual((result,last),('duplicate',original))
        self.assertFalse(self.b.writes)
        self.a.data=payload_changed(self.a.data)
        result,last=self.engine.publish(self.a,self.b,original,self.stop,time.monotonic()+2)
        self.assertEqual(result,'groups')
        self.assertEqual(last,self.a.data)
        self.assertEqual(len(self.b.writes),1)
