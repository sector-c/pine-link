import socket
import struct
import threading
import time
import unittest
from unittest.mock import Mock

from hub.manager import HubManager
from tests.hub_synthetic_backend import SyntheticHubBackend

INFO = (('pbpx-95503', '8aa991b0', '1.10'), 0)


class Client:
    def __init__(self, endpoint):
        self.endpoint = endpoint
        self.info = None
        self.probes = 0
        self.closes = 0

    def probe(self):
        self.probes += 1
        return self.info

    def close(self):
        self.closes += 1


class HubTests(unittest.TestCase):
    def setUp(self):
        self.clients = {}
        def factory(name):
            self.clients[name] = Client(name)
            return self.clients[name]
        self.hub = HubManager(('28011', '28012', '28013'), client_factory=factory, backend=SyntheticHubBackend(),
                              probe=Client.probe, interval=.001)
        self.addCleanup(self.hub.close)

    def connect(self, *names):
        for name in names:
            self.clients[name].info = INFO
        self.hub.tick()

    def test_empty_hub_and_repeated_arrival_departure(self):
        self.hub.tick()
        self.assertTrue(all(n.state == 'offline' for n in self.hub.snapshot()))
        for generation in range(1, 4):
            self.connect('28011')
            self.assertEqual(self.hub.snapshot()[0].generation, generation)
            self.clients['28011'].info = None
            self.hub.tick()
            self.assertEqual(self.hub.snapshot()[0].state, 'offline')
            self.assertFalse(self.hub.closed)
        self.assertEqual(sum(e.kind == 'endpoint_detected' for e in self.hub.drain_events()), 3)

    def test_session_lease_and_independent_discovery(self):
        self.connect('28011', '28012')
        driver = Mock()
        driver.poll.return_value = True
        sid = self.hub.start_session(('28011', '28012'), driver)
        counts = [self.clients[n].probes for n in ('28011', '28012')]
        self.connect('28013')
        self.assertEqual(counts, [self.clients[n].probes for n in ('28011', '28012')])
        self.assertEqual(self.hub.snapshot()[2].state, 'detected')
        self.assertEqual(self.hub.snapshot()[0].session, sid)
        with self.assertRaises(ValueError):
            self.hub.start_session(('28012', '28013'), Mock())
        driver.poll.return_value = False
        self.hub.tick()
        driver.close.assert_called_once_with((self.clients['28011'], self.clients['28012']))
        self.assertFalse(self.hub.closed)
        self.assertTrue(all(n.state == 'detected' for n in self.hub.snapshot()))
        self.assertGreater(self.hub.start_session(('28011', '28012'), Mock()), sid)

    def test_fault_isolated_and_failed_cleanup_quarantines(self):
        self.connect('28011', '28012', '28013')
        driver = Mock()
        driver.poll.side_effect = RuntimeError('lost peer')
        driver.close.side_effect = RuntimeError('unconfirmed cleanup')
        self.hub.start_session(('28011', '28012'), driver)
        self.hub.tick()
        self.assertTrue(self.hub.cleanup_failed)
        self.assertEqual([n.state for n in self.hub.snapshot()], ['quarantined', 'quarantined', 'detected'])
        with self.assertRaises(ValueError):
            self.hub.start_session(('28011',), Mock())
        self.assertFalse(self.hub.closed)
        self.assertIn('session_cleanup_failed', [e.kind for e in self.hub.drain_events()])

    def test_application_shutdown_closes_active_session_and_clients(self):
        self.connect('28011')
        driver = Mock()
        driver.poll.return_value = True
        self.hub.start_session(('28011',), driver)
        stop = threading.Event()
        stop.set()
        self.assertEqual(self.hub.run(stop), 0)
        driver.close.assert_called_once()
        self.assertTrue(all(p.closes for p in self.clients.values()))
        self.hub.close()
        driver.close.assert_called_once()
        with self.assertRaises(RuntimeError):
            self.hub.tick()

    def test_zero_configured_endpoints_and_deadline(self):
        hub = HubManager((), interval=.001)
        self.assertEqual(hub.run(threading.Event(), time.monotonic() + .005), 0)
        self.assertTrue(hub.closed)
        self.assertEqual(hub.snapshot(), ())

    def test_invalid_config(self):
        for endpoints in (('28011', '028011'), ('0',), tuple(str(i) for i in range(1, 10))):
            with self.assertRaises(ValueError):
                HubManager(endpoints)
        with self.assertRaises(ValueError):
            HubManager(interval=0)


class RealTransportTests(unittest.TestCase):
    def test_loopback_pine_arrival_and_departure(self):
        listener = socket.socket()
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
        hub = HubManager((str(port),))
        self.addCleanup(hub.close)
        self.addCleanup(listener.close)
        hub.tick()
        self.assertEqual(hub.snapshot()[0].state, 'offline')
        listener.listen(1)
        errors = []
        def server():
            try:
                listener.settimeout(3)
                conn, _ = listener.accept()
                with conn:
                    conn.settimeout(3)
                    from pine_sol import receive
                    request = receive(conn, 8)
                    if request != struct.pack('<I', 8) + bytes((12, 13, 14, 15)):
                        raise AssertionError('unexpected discovery command')
                    fields = [s.encode() + b'\0' for s in INFO[0]]
                    reply = b'\0' + b''.join(struct.pack('<I', len(s)) + s for s in fields) + struct.pack('<I', 0)
                    conn.sendall(struct.pack('<I', len(reply) + 4) + reply)
            except Exception as exc:
                errors.append(exc)
        worker = threading.Thread(target=server, daemon=True)
        worker.start()
        hub.tick()
        self.assertEqual(hub.snapshot()[0].info, INFO)
        worker.join(4)
        self.assertFalse(worker.is_alive())
        self.assertFalse(errors)
        listener.close()
        hub.tick()
        self.assertEqual(hub.snapshot()[0].state, 'offline')
        self.assertFalse(hub.closed)
