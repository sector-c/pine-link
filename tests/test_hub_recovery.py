"""PH-07 recovery: bounded local transport, native liveness and terminal discard."""
import socket
import struct
import threading
import time
import unittest
from unittest.mock import Mock

from pine_go import Pine, receive
from hub.manager import HubManager
from tests.hub_synthetic_backend import SyntheticHubBackend
from tests.test_hub_lifecycle import Client
from hub.node import ProcessIdentity
from research.gt3.full_resident_host import _LateWorkerHost, MemoryPeer, FullHostFault
from research.gt3.mailbox_host import MAGIC, MailboxLayout, MailboxHost
from tests.test_gt3_full_resident_host import FakePine
from tests.test_gt3_mailbox_host import Fake
from engines.ee_rpc_relay import RpcBus, PFIS, PFIM, FRAME, selector, FAILURE


class RecoveryTests(unittest.TestCase):
    def test_repeated_crash_reconnect_preserves_other_session(self):
        clients = {}
        ids = {p: ProcessIdentity(p, 1, 'boot') for p in (28011, 28012, 28013)}
        def factory(ep):
            clients[ep] = Client(ep)
            return clients[ep]
        hub = HubManager(tuple(str(p) for p in ids), client_factory=factory,
                         probe=Client.probe, backend=SyntheticHubBackend(),
                         identity_provider=ids.get)
        self.addCleanup(hub.close)
        hub.tick()
        other = Mock(); other.poll.return_value = True
        survivor = hub.start_session(('28013',), other)
        old = None
        for cycle in range(1, 6):
            token = hub.snapshot()[0].token
            if old is not None:
                self.assertNotEqual(token, old)
            driver = Mock(); driver.poll.return_value = True
            sid = hub.start_session(('28011','28012'), driver)
            ids.pop(28011); clients['28011'].info = None
            hub.tick()
            driver.poll.assert_not_called(); driver.close.assert_called_once()
            self.assertFalse(hub.closed or hub.cleanup_failed or hub.lease_current(sid, token))
            self.assertEqual(hub.snapshot()[2].session, survivor)
            self.assertEqual(hub.snapshot()[0].state, 'offline')
            self.assertIn(('28011', sid), [(e.endpoint,e.session) for e in hub.drain_events()
                                          if e.kind == 'session_endpoint_faulted'])
            old = token
            ids[28011] = ProcessIdentity(28011, cycle+1, 'boot')
            clients['28011'].epoch += 1
            clients['28011'].info = clients['28012'].info
            hub.tick()
            self.assertEqual(hub.snapshot()[0].state, 'detected')
        self.assertGreaterEqual(other.poll.call_count, 10)
        other.close.assert_not_called()

    def test_pine_slow_partial_reply_has_absolute_deadline(self):
        listener = socket.socket(); listener.bind(('127.0.0.1',0)); listener.listen(1)
        self.addCleanup(listener.close)
        requests = []
        def serve():
            with listener.accept()[0] as c:
                c.settimeout(2)
                try:
                    requests.append(receive(c, 9))
                    for byte in struct.pack('<IBI',9,0,123):
                        c.sendall(bytes((byte,))); time.sleep(.045)
                except (OSError, EOFError):
                    pass
        worker = threading.Thread(target=serve, daemon=True); worker.start()
        p = Pine(listener.getsockname()[1], exchange_timeout=.15)
        self.addCleanup(p.close)
        start = time.monotonic()
        with self.assertRaises(TimeoutError): p.read(0)
        elapsed = time.monotonic()-start
        self.assertLess(elapsed,.5)
        self.assertIsNone(p.connection_snapshot())
        worker.join(2)
        self.assertEqual(len(requests),1)

    def test_native_heartbeat_pause_resume_and_stall(self):
        now = [0.]
        a,b=FakePine(),FakePine(); p,q=MemoryPeer(a),MemoryPeer(b)
        host=_LateWorkerHost((p,q),heartbeat_timeout=3,clock=lambda:now[0])
        layout=MailboxLayout()
        host.verify(p,layout)  # pre-bind never treated as stalled
        now[0]=100.;host.verify(p,layout)
        a.words_.update({layout.proof:MAGIC,layout.proof+4:1,layout.proof+8:1})
        host.verify(p,layout)
        now[0]+=2;host.verify(p,layout)
        host.observe_vm(p,1);now[0]+=100;host.verify(p,layout)
        host.observe_vm(p,0);host.verify(p,layout)
        now[0]+=2;a.words_[layout.proof+8]=2;host.verify(p,layout)
        now[0]+=3
        with self.assertRaisesRegex(FullHostFault,'heartbeat stalled'):host.verify(p,layout)
        self.assertFalse(host.ready[id(q)])

    def test_expired_rpc_count_and_terminal_abandon(self):
        now=[0.];bus=RpcBus((b'PINE0001',b'PINE0002'),clock=lambda:now[0])
        bus.submit(0,1,PFIM,0xC8000000);bus.completions(0)
        bus.submit(0,2,PFIS,selector(1,2),bytes(FRAME))
        self.assertIsNotNone(bus.peers[0].pending)
        now[0]=4.;bus.tick()
        self.assertEqual(bus.timeouts,[1,0])
        self.assertEqual(struct.unpack_from('<I',bus.peers[0].completions[0].payload)[0],FAILURE)
        bus.abandon();bus.abandon()
        self.assertTrue(bus.closed)
        self.assertTrue(all(not p.pending and not p.outstanding and not p.completions and
                            not p.callbacks and not any(p.queues.values()) for p in bus.peers))

    def test_corrupt_mailbox_discards_host_work_without_guest_writes(self):
        a,b=Fake(),Fake();host=MailboxHost((a,b))
        host.step();a.request(0,1,0,b'abcdefgh');host.step()
        self.assertTrue(host.events[1]);a.writes.clear();b.writes.clear()
        b.put(b.layout.proof,bytes(4))
        with self.assertRaises(RuntimeError):host.step()
        self.assertTrue(host.faulted and host.bus.closed)
        self.assertFalse(host.active or host.last or any(host.events))
        self.assertTrue(all(not p.outstanding and not p.completions and not p.callbacks
                            for p in host.bus.peers))
        self.assertEqual((a.writes,b.writes),([],[]))
        with self.assertRaises(RuntimeError):host.step()


if __name__=='__main__':unittest.main()
