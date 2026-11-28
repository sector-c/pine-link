"""Revision-specific frame relay contract tests; no real emulator involved."""
import hashlib
import struct
import unittest
from dataclasses import replace
from unittest.mock import patch
from arcade_profiles import EX, JP, ee_address
from arcade_discovery import open_experimental_relay
from engines.system2x6_frame_relay import FrameRelay, TX, RX, CTX, FLAGS, STOCK_SCHEDULERS
from tests.test_arcade_discovery import Client


class PausedClient(Client):
    def __init__(self, endpoint, profile, role):
        super().__init__(endpoint, profile, role)
        self.profile = profile
        self.writes = []
        d = profile.data_delta
        # Mode 3, ACK 0x45/0x46, native sequence 255, counter rollover.
        self.source = profile.packet_header + b'\x00\x00\x03' + bytes([0x45+role, 255])
        self.memory[ee_address(TX+d)] = int.from_bytes(self.source[:4], 'little')
        self.memory[ee_address(TX+d+4)] = int.from_bytes(self.source[4:]+b'\0', 'little')
        self.memory[ee_address(CTX+d+16)] = 65535
        self.memory[ee_address(CTX+d+0x4c)] = 255 << 8

    def call(self, data):
        for opcode, address, value in struct.iter_unpack('<BII', data):
            assert opcode == 6
            self.writes.append((address,value))
            self.memory[address] = value
        return b''

    def consume(self):
        d = self.profile.data_delta
        payload = self.block(ee_address(RX+d,8),8)
        self.memory[ee_address(RX+d)] &= 0xffff0000
        self.memory[ee_address(CTX+d+16)] = 0
        self.memory[ee_address(CTX+d+0x4c)] = payload[5]<<16


class ReferenceRelayTests(unittest.TestCase):
    def setUp(self):
        fixture = {k: (a, hashlib.sha256(bytes(288)).hexdigest())
                   for k, (a, _) in STOCK_SCHEDULERS.items()}
        self.enterContext(patch.dict(STOCK_SCHEDULERS, fixture))

    def test_modified_scheduler_rejected_before_writes(self):
        a,b=[PausedClient(chr(97+i),JP,i) for i in range(2)]
        b.memory[ee_address(STOCK_SCHEDULERS[JP.id][0])] = 1
        r=FrameRelay([a,b],profile=JP)
        with self.assertRaisesRegex(RuntimeError,'original scheduler'):r.exchange_bounded(lambda _:None)
        self.assertTrue(r.failed); self.assertEqual(a.writes+b.writes,[])
    def test_both_profiles_use_same_receipt_contract(self):
        for profile in (EX,JP):
            with self.subTest(profile=profile.id):
                clients = [PausedClient(chr(97+i),profile,i) for i in range(2)]
                relay = FrameRelay(clients,profile=profile)
                calls=[]
                def advance(pending):
                    calls.append(pending)
                    # Emulate one loading delay; never re-publish while pending.
                    clients[0 if len(calls)==1 else 1].consume()
                result = relay.exchange_bounded(advance,max_steps=2)
                self.assertEqual(calls,[(0,1),(1,)])
                self.assertEqual([r['ack'] for r in result['after']],[0x46,0x45])
                self.assertEqual([r['expected'] for r in result['after']],[0,0])
                self.assertEqual([r['frame_counter'] for r in result['after']],[0,0])
                self.assertEqual([r['sequence_relation'] for r in result['receipts']],['expected']*2)
                for c in clients:
                    self.assertEqual([a for a,_ in c.writes],[ee_address(RX+profile.data_delta),ee_address(RX+profile.data_delta+4),ee_address(FLAGS+profile.data_delta)])
    def test_wrong_header_latches_before_writes(self):
        a,b=[PausedClient(chr(97+i),JP,i) for i in range(2)]
        a.memory[ee_address(TX+JP.data_delta)]=0x3155
        r=FrameRelay([a,b],profile=JP)
        with self.assertRaisesRegex(RuntimeError,'source header'):r.exchange_bounded(lambda _:None)
        self.assertTrue(r.failed); self.assertEqual(a.writes+b.writes,[])
    def test_mixed_revision_and_automatic_jp_rejected(self):
        a=PausedClient('a',JP,0); b=PausedClient('b',EX,1)
        with self.assertRaises(RuntimeError):FrameRelay([a,b],profile=JP).exchange_bounded(lambda _:None)
        self.assertEqual(a.writes+b.writes,[])
        with self.assertRaisesRegex(RuntimeError,'no qualified experimental relay'):
            open_experimental_relay(a,PausedClient('b',JP,1))
    def test_normalized_duplicate_and_unrecognized_profile_rejected(self):
        a,b=PausedClient('28011',EX,0),PausedClient('028011',EX,1)
        with self.assertRaises(RuntimeError):FrameRelay([a,b])
        with self.assertRaises(RuntimeError):FrameRelay([a,b],profile=replace(JP,data_delta=0))
    def test_wrong_native_receipt_fails_closed(self):
        clients=[PausedClient(chr(97+i),JP,i) for i in range(2)]
        relay=FrameRelay(clients,profile=JP)
        def advance(pending):
            for c in clients:c.consume()
            clients[1].memory[ee_address(CTX+JP.data_delta+0x4c)]=0
        with self.assertRaisesRegex(RuntimeError,'acknowledgement'):relay.exchange_bounded(advance)
        self.assertTrue(relay.failed)
        with self.assertRaisesRegex(RuntimeError,'failed relay session'):relay.exchange_bounded(advance)

if __name__=='__main__':unittest.main()
