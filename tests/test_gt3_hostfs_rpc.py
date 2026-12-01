"""Real compiled C IOP peer + host GT3 PFIM/PFIS/PFWE reference loop.

The native file-backed C peer is compiled but not an IRX; no in-game SIF
claims are implied. The original RPC model is the existing RpcBus.
"""
import tempfile
from pathlib import Path
import unittest

from adapters.gt3.hostfs_rpc import (RpcPacket, RpcWireRejected,
                                    HostFsRpcSession, REQUEST, RESPONSE, EVENT)
from engines.ee_rpc_relay import PFIM, PFIS, PFWE, STATUS, MESSAGE, FRAME, REPLY, selector
from tests.test_gt3_ioman_bridge import RealCFileBridgeTests, Guest

class RpcCodecTests(unittest.TestCase):
    def test_pfwe_and_pfis_limit(self):
        packet=RpcPacket(RESPONSE, PFIS, 1, 0, b'x'*REPLY)
        self.assertEqual(RpcPacket.decode(packet.encode()),packet)
        self.assertLessEqual(len(packet.encode()),1024)
        self.assertEqual(len(RpcPacket(EVENT,PFWE,2,STATUS,b'x'*76).encode()),100)
        self.assertEqual(len(RpcPacket(REQUEST,PFIS,2,0x88000001,b'x'*FRAME).encode()),148)

    def test_malformed_lengths_and_services_rejected(self):
        for kind,service,sel,body in [
            (REQUEST,PFIS,0,b''), (REQUEST,PFIM,0,b''),
            (EVENT,PFWE,STATUS,b''), (EVENT,PFIM,STATUS,b'x'*76),
            (RESPONSE,PFIS,0,b'x'*124)]:
            with self.subTest(kind=kind,service=service),self.assertRaises(RpcWireRejected):
                RpcPacket(kind,service,2,sel,body)
        good=RpcPacket(REQUEST,PFIM,2,0,b'12345678').encode()
        for change in (good[:-1],good[:6]+b'\x01'+good[7:], b'BAD!'+good[4:]):
            with self.assertRaises(RpcWireRejected):RpcPacket.decode(change)


class RpcHostResponsePriorityTests(unittest.TestCase):
    def test_original_pfim_response_bypasses_prior_peer_callback_flood(self):
        # The blocked EE original SIF caller cannot progress until RESPONSE.
        with tempfile.TemporaryDirectory() as root:
            media=[Path(root)/'a',Path(root)/'b']
            for p in media:p.mkdir()
            session=HostFsRpcSession(media,(b'PINE0001',b'PINE0002'))
            try:
                for j in range(40):
                    session._enqueue(0,RpcPacket(EVENT,PFWE,j+1,MESSAGE,bytes(12)))
                session._enqueue(0,RpcPacket(RESPONSE,PFIM,41,0))
                self.assertEqual(session._next_packet(0).kind,RESPONSE)
                self.assertEqual([session._next_packet(0).request_id for _ in range(40)],list(range(1,41)))
                self.assertEqual((len(session.urgent[0]),len(session.outbox[0])),(0,0))
            finally:session.close()

    def test_two_simultaneous_original_ee_pfim_calls_cannot_deadlock_on_peer_callbacks(self):
        # Each original EE may be inside a synchronous PFIM call while
        # asynchronous callbacks remain queued for the OTHER peer. The
        # former cross-peer reply gate left BOTH SIF calls waiting forever.
        with tempfile.TemporaryDirectory() as root:
            media=[Path(root)/'a',Path(root)/'b']
            for p in media:p.mkdir()
            session=HostFsRpcSession(media,(b'PINE0001',b'PINE0002'))
            try:
                session._enqueue(0,RpcPacket(EVENT,PFWE,1,MESSAGE,bytes(12)))
                session._enqueue(1,RpcPacket(EVENT,PFWE,2,MESSAGE,bytes(12)))
                session._enqueue(0,RpcPacket(RESPONSE,PFIM,3,0))
                session._enqueue(1,RpcPacket(RESPONSE,PFIM,4,0))
                session.callback_inflight[:]=[True,True]
                self.assertTrue(session._eligible_urgent(0))
                self.assertTrue(session._eligible_urgent(1))
                self.assertEqual(session._next_packet(0).request_id,3)
                self.assertEqual(session._next_packet(1).request_id,4)
                self.assertEqual(len(session.outbox[0]),1)
                self.assertEqual(len(session.outbox[1]),1)
            finally:session.close()

    def test_shared_queue_bound_includes_urgent_responses(self):
        with tempfile.TemporaryDirectory() as root:
            media=[Path(root)/'a',Path(root)/'b']
            for p in media:p.mkdir()
            session=HostFsRpcSession(media,(b'PINE0001',b'PINE0002'))
            try:
                for j in range(63):
                    session._enqueue(0,RpcPacket(EVENT,PFWE,j+1,MESSAGE,bytes(12)))
                session._enqueue(0,RpcPacket(RESPONSE,PFIM,99,0))
                with self.assertRaises(RpcWireRejected):
                    session._enqueue(0,RpcPacket(RESPONSE,PFIM,100,0))
            finally:session.close()


class RpcHostResetGenerationTests(unittest.TestCase):
    def test_genuine_reset_drops_unsent_old_callbacks_not_original_rpc_replies(self):
        # RpcBus clears its own callback queue on PFIM RESET. The host
        # delivery outbox belongs to a different layer and must also be
        # generation-bound, or stale MESSAGEs can follow RESET/STATUS.
        with tempfile.TemporaryDirectory() as root:
            media = [Path(root)/'a', Path(root)/'b']
            for p in media: p.mkdir()
            session = HostFsRpcSession(media, (b'PINE0001', b'PINE0002'))
            try:
                session._enqueue(0, RpcPacket(EVENT, PFWE, 1, MESSAGE, bytes(12)))
                session._enqueue(1, RpcPacket(EVENT, PFWE, 2, MESSAGE, bytes(12)))
                # A reply already waiting for EE delivery must survive reset.
                session._enqueue(0, RpcPacket(RESPONSE, PFIM, 90, 0))
                session.bus.submit(0, 91, PFIM, 0x40000000)
                self.assertEqual(session.bus.generation, 1)
                self.assertTrue(session.tick(), session.fault)
                self.assertEqual(session.bus_generation, 1)
                self.assertEqual(session.stale_callbacks_discarded, 2)
                self.assertEqual([p.selector for p in session.outbox[0]], [STATUS])
                self.assertEqual([p.selector for p in session.outbox[1]],
                                 [0xFFFFFFFE, STATUS])
                self.assertEqual([p.request_id for p in session.urgent[0]],
                                 [90, 91])
            finally:
                session.close()


class RpcHostObservedKeyExperimentTests(unittest.TestCase):
    def test_opt_in_exact_retail_key_preserves_every_native_pfim_reply(self):
        from research.gt3.session_key_announcements import OBSERVED_KEY
        with tempfile.TemporaryDirectory() as root:
            media=[Path(root)/'a',Path(root)/'b']
            for p in media:p.mkdir()
            session=HostFsRpcSession(media,(b'PINE0001',b'PINE0002'),
                                      coalesce_observed_key=True,
                                      key_refresh_seconds=2.0)
            try:
                for i in range(2): session.bus.callbacks(i)
                for rid in range(1,301):
                    session.bus.submit(0,rid,PFIM,0,OBSERVED_KEY)
                    self.assertEqual(len(session.bus.completions(0)),1)
                self.assertEqual(len(session.bus.callbacks(1)),1)
                self.assertEqual(session.key_policy.coalesced,299)
                self.assertEqual(session.key_policy.forwarded,1)
            finally:session.close()

    def test_key_policy_is_disabled_by_default_and_requires_explicit_optin(self):
        with tempfile.TemporaryDirectory() as root:
            media=[Path(root)/'a',Path(root)/'b']
            for p in media:p.mkdir()
            with self.assertRaises(ValueError):
                HostFsRpcSession(media,(b'PINE0001',b'PINE0002'),key_refresh_seconds=2.0)
            session=HostFsRpcSession(media,(b'PINE0001',b'PINE0002'))
            try:self.assertIsNone(session.key_policy)
            finally:session.close()


class RpcSessionIdleHeartbeatTests(unittest.TestCase):
    def test_two_connected_idle_guests_remain_alive(self):
        from adapters.gt3.hostfs_bridge import SimulatedIop
        with tempfile.TemporaryDirectory() as root:
            media = [Path(root)/'a', Path(root)/'b']
            for p in media: p.mkdir()
            now = [30.0]
            clock = lambda: now[0]
            guests = [SimulatedIop(p) for p in media]
            for guest in guests: guest.boot()
            session = HostFsRpcSession(media, (b'PINE0001', b'PINE0002'),
                                       timeout=3.0, clock=clock)
            try:
                for step in range(200):
                    self.assertTrue(session.tick(), session.fault)
                    for guest in guests: guest.poll()
                    self.assertTrue(session.tick(), session.fault)
                    now[0] += .2
                self.assertTrue(all(b.state == 'connected' for b in session.bridges))
                self.assertGreater(now[0], 60)
            finally:
                session.close()


class RpcHostLoopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        RealCFileBridgeTests.setUpClass()
        cls.dll=RealCFileBridgeTests.dll
    @classmethod
    def tearDownClass(cls):
        RealCFileBridgeTests.tearDownClass()
    def setUp(self):
        self.tmpdir=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.root=Path(self.tmpdir.name)
        self.guests=[]
        self.addCleanup(lambda:[g.close() for g in self.guests])
        self.paths=[self.root/'player1',self.root/'player2']
        for path in self.paths:path.mkdir()
        self.host=HostFsRpcSession(self.paths,(b'PINE0001',b'PINE0002'))
        self.addCleanup(self.host.close)
        self.players=[self.guest(path) for path in self.paths]
        self.responses=[[],[]]
    def guest(self,root):
        g=Guest(self.dll,root)
        self.guests.append(g)
        return g
    def exchange(self,loops=40):
        for _ in range(loops):
            self.host.tick()
            for i,guest in enumerate(self.players):
                code=guest.tick()
                self.assertEqual(code,0,f'guest {i} tick code {code}')
                n,data=guest.receive()
                if n>0:self.responses[i].append(RpcPacket.decode(data))
            if self.host.closed:
                raise AssertionError(self.host.fault)
    def settle(self):
        self.exchange(12)
        self.assertTrue(all(p.connected for p in self.players))
        self.assertTrue(any(x.kind==EVENT and x.selector==STATUS for x in self.responses[0]))
        self.assertTrue(any(x.kind==EVENT and x.selector==STATUS for x in self.responses[1]))
        self.responses=[[],[]]
    def test_two_original_pfim_control_and_pfwe_message(self):
        self.settle()
        packet=RpcPacket(REQUEST,PFIM,5,0,b'abcdefgh')
        self.assertEqual(self.players[0].data(packet.encode()),0)
        self.exchange()
        self.assertTrue(any(x.kind==RESPONSE and x.request_id==5 for x in self.responses[0]))
        messages=[x for x in self.responses[1] if x.kind==EVENT and x.selector==MESSAGE]
        self.assertTrue(messages)
        self.assertEqual(messages[0].payload[4:],b'abcdefgh')
    def test_sustained_two_way_original_pfim_keys_are_rate_limited(self):
        self.settle()
        total=50
        for turn in range(total):
            for i in (0,1):
                payload=bytes([i, turn])+b'keyMSG'
                self.assertEqual(len(payload),8)
                self.assertEqual(self.players[i].data(
                    RpcPacket(REQUEST,PFIM,1000+turn,payload=payload,
                              selector=0).encode()),0)
            self.exchange(16)
            self.assertLessEqual(len(self.host.outbox[0])+len(self.host.urgent[0]),64)
            self.assertLessEqual(len(self.host.outbox[1])+len(self.host.urgent[1]),64)
        self.exchange(40)
        for i in (0,1):
            answers=[x.request_id for x in self.responses[i] if x.kind==RESPONSE]
            messages=[x for x in self.responses[i] if x.kind==EVENT and x.selector==MESSAGE]
            self.assertEqual(answers,list(range(1000,1000+total)))
            self.assertEqual(len(messages),total)

    def test_two_original_pfis_requests_complete_with_full_reply(self):
        self.settle()
        for i in (0,1):
            self.players[i].data(RpcPacket(REQUEST,PFIM,10+i,0xC0000000|(1<<27)).encode())
        self.exchange(25)
        self.responses=[[],[]]
        # The original bus requires a mode-0 initial frame before mode-1
        # exchange can consume the previous peer sequence.
        for i in (0,1):
            self.players[i].data(RpcPacket(REQUEST,PFIS,16+i,selector(0,1),
                                          bytes([0x50+i])*FRAME).encode())
        self.exchange(30)
        self.responses=[[],[]]
        for i in (0,1):
            self.players[i].data(RpcPacket(REQUEST,PFIS,20+i,selector(1,2),
                                          bytes([0x60+i])*FRAME).encode())
        self.exchange(50)
        for i in (0,1):
            result=[x for x in self.responses[i] if x.kind==RESPONSE and x.request_id==20+i]
            self.assertTrue(result,f'No PFIS completion for {i}: {self.host.fault}')
            self.assertEqual(len(result[0].payload),REPLY)
    def test_invalid_guest_frame_closes_session(self):
        self.settle()
        self.players[0].data(b'invalid-rpc-wire')
        self.assertFalse(self.host.tick())
        self.assertTrue(self.host.closed)
        self.assertIn('invalid',self.host.fault)

if __name__=='__main__':unittest.main()
