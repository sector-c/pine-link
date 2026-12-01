import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

from arcade_profiles import EX, JP, ee_address as A
from adapters.cobra.direct_session import (DirectPeer, RestartRequired, claim_generations,
                                  session)
from pine_sol import W
from research.cobra_live_profile import LiveMap
from tests.test_cobra_direct import Backend, Client


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.backend = Backend()
        self.backend.capabilities.private_file_permissions = True
        self.backend.ids = {pid: SimpleNamespace(pid=pid, start_ticks=1, boot_id='boot')
                            for pid in (11, 12)}
        self.stop = threading.Event()
        self.clients = []
        self.map = LiveMap(EX)
        self.claimed = []
        self.relay_calls = []

    def factory(self, name, backend):
        c = Client(name, backend)
        c.call = lambda command: c.calls.append(command) or b''
        self.clients.append(c)
        return c

    def startup(self, peers, profile):
        self.assertIs(profile, EX)
        outer = self
        class Fixture:
            detected_profile = EX
            order = (1, 0)
            clients = peers[::-1]
            attempted = False
            def initialize(self, timeout, *, health, before_write):
                health()
                before_write()
                self.attempted = True
                for i, peer in enumerate(self.clients):
                    peer.call(W(A(outer.map.mirror), i) + W(A(outer.map.flags), 0x61+8*i))
                return {'revision': EX.id}
        return Fixture()

    def claim(self, peers, *, reserve=True):
        if reserve:
            self.claimed.append(tuple(p.identity for p in peers))
        claim_generations(peers, self.root/'markers', reserve=reserve)

    def relay(self, clients, evidence, seconds, *, profile, cold):
        self.assertIs(profile, EX)
        self.assertTrue(cold)
        self.relay_calls.append(clients)
        clients[0].call(W(A(self.map.rx+4), 1)+W(A(self.map.rx), 2))

    def run_session(self, name='evidence', seconds=1, **kwargs):
        options = dict(backend=self.backend, stop=self.stop, client_factory=self.factory,
                       startup_factory=self.startup, relay=self.relay, claim=self.claim)
        options.update(kwargs)
        return session(('/a','/b'), 1, seconds, self.root/name, **options)

    def test_changed_discovery_generation_refuses_before_arm(self):
        expected=tuple(self.backend.ids.values())
        self.backend.ids[12]=SimpleNamespace(pid=12,start_ticks=2,boot_id='boot')
        with self.assertRaisesRegex(RuntimeError,'generations changed'):
            self.run_session(expected_generations=expected)
        self.assertFalse(self.claimed or any(c.calls for c in self.clients))
        self.assertTrue(all(c.closed for c in self.clients))

    def test_only_bound_auto_session_can_be_unlimited(self):
        with self.assertRaises(ValueError):self.run_session(seconds=None)
        def relay(clients,evidence,seconds,**kw):
            self.assertIsNone(seconds)
            self.stop.set()
        self.assertEqual(self.run_session(seconds=None,expected_generations=tuple(self.backend.ids.values()),relay=relay),130)

    def test_success_native_order_and_disconnect(self):
        self.assertEqual(self.run_session(), 0)
        self.assertEqual(len(self.claimed), 1)
        self.assertEqual([p.endpoint for p in self.relay_calls[0]], ['/b','/a'])
        self.assertTrue(all(c.closed for c in self.clients))
        self.assertEqual([len(c.calls) for c in self.clients], [1,2])

    def test_previous_arm_rejected_and_new_generations_allowed(self):
        self.assertEqual(self.run_session(), 0)
        with self.assertRaises(RestartRequired): self.run_session('again')
        self.assertFalse(any(c.calls for c in self.clients[-2:]))
        self.backend.ids = {pid: SimpleNamespace(pid=pid, start_ticks=2, boot_id='boot')
                            for pid in (11, 12)}
        self.assertEqual(self.run_session('fresh'), 0)

    def test_cancel_before_acquisition(self):
        self.stop.set()
        self.assertEqual(self.run_session(), 130)
        self.assertFalse(self.clients or self.claimed or self.relay_calls)

    def test_cancel_during_relay_closes_no_more_writes(self):
        def relay(clients, *args, **kwargs):
            self.stop.set()
            clients[0].call(W(A(self.map.rx+4), 1)+W(A(self.map.rx), 2))
        self.assertEqual(self.run_session(relay=relay), 130)
        self.assertEqual([len(c.calls) for c in self.clients], [1,1])
        self.assertTrue(all(c.closed for c in self.clients))
        self.assertEqual(len(self.claimed),1)

    def test_cancel_between_initialization_writes(self):
        def factory(name, backend):
            c = self.factory(name, backend)
            if name == '/b':
                def call(command):
                    c.calls.append(command); self.stop.set(); return b''
                c.call = call
            return c
        self.assertEqual(self.run_session(client_factory=factory),130)
        self.assertEqual([len(c.calls) for c in self.clients],[0,1])
        self.assertTrue(all(c.closed for c in self.clients))
        self.assertFalse(self.relay_calls)

    def test_failed_write_no_retry(self):
        def factory(name, backend):
            c = self.factory(name, backend)
            if name == '/b':
                def call(command):
                    c.calls.append(command); raise EOFError('lost reply')
                c.call = call
            return c
        with self.assertRaises(EOFError): self.run_session(client_factory=factory)
        self.assertEqual([len(c.calls) for c in self.clients],[0,1])
        self.assertTrue(all(c.closed for c in self.clients))
        self.assertFalse(self.relay_calls)

    def test_jp_arm_rejected(self):
        def startup(peers, profile):
            s = self.startup(peers, profile)
            s.detected_profile = JP
            return s
        with self.assertRaisesRegex(RuntimeError, 'EX native role'):
            self.run_session(startup_factory=startup)
        self.assertFalse(self.claimed or any(c.calls for c in self.clients))

    def test_jp_session_uses_only_jp_map(self):
        m = LiveMap(JP)
        def startup(peers, profile):
            self.assertIs(profile, JP)
            class Fixture:
                detected_profile = JP
                order = (1,0)
                clients = peers[::-1]
                attempted = False
                def initialize(self, timeout, *, health, before_write):
                    health(); before_write(); self.attempted = True
                    for i, peer in enumerate(self.clients):
                        peer.call(W(A(m.mirror),i)+W(A(m.flags),0x61+8*i))
                    return {'revision':JP.id}
            return Fixture()
        def relay(peers, evidence, seconds, *, profile, cold):
            self.assertIs(profile, JP); self.assertTrue(cold)
            peers[0].call(W(A(m.rx+4),1)+W(A(m.rx),2))
            with self.assertRaisesRegex(RuntimeError,'RX write contract'):
                peers[0].call(W(A(self.map.rx+4),1)+W(A(self.map.rx),2))
        self.assertEqual(self.run_session(profile=JP,startup_factory=startup,relay=relay),0)
        self.assertEqual([len(c.calls) for c in self.clients],[1,2])
        self.assertTrue(all(c.closed for c in self.clients))

    def test_jp_arm_rejects_ex_initialization(self):
        peer=DirectPeer(self.factory('/a',self.backend),self.backend)
        peer.arm(0,lambda:None,profile=JP)
        with self.assertRaisesRegex(RuntimeError,'unapproved'):
            peer.call(W(A(self.map.mirror),0)+W(A(self.map.flags),0x61))
        self.assertFalse(peer.client.calls)

    def test_write_contract_and_single_init(self):
        peer = DirectPeer(self.factory('/a', self.backend), self.backend)
        plan = W(A(self.map.mirror),0)+W(A(self.map.flags),0x61)
        with self.assertRaisesRegex(RuntimeError,'unapproved'): peer.call(plan)
        peer.arm(0,lambda:None)
        peer.call(plan)
        with self.assertRaisesRegex(RuntimeError,'unapproved'): peer.call(plan)
        peer.enable_relay()
        for command in (plan, W(A(self.map.rx),0)+W(A(self.map.rx+4),1),
                        W(A(self.map.rx+2048),0)+W(A(self.map.rx),1)):
            with self.assertRaisesRegex(RuntimeError,'RX write contract'): peer.call(command)
        self.assertEqual(peer.client.calls,[plan])

    def test_peer_loss_rejects_publication(self):
        def relay(clients, *args, **kwargs):
            self.backend.ids.pop(11)
            clients[0].call(W(A(self.map.rx+4),1)+W(A(self.map.rx),2))
        with self.assertRaisesRegex(RuntimeError,'changed'): self.run_session(relay=relay)
        self.assertEqual([len(c.calls) for c in self.clients],[1,1])
        self.assertTrue(all(c.closed for c in self.clients))

    def test_insecure_marker_directory_rejected(self):
        markers=self.root/'markers'; markers.mkdir(mode=0o755); markers.chmod(0o755)
        with self.assertRaisesRegex(RuntimeError,'private'): self.run_session()
        self.assertFalse(any(c.calls for c in self.clients))


if __name__ == '__main__':
    unittest.main()
