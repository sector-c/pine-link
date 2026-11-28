import os
import socket
import struct
import subprocess
import sys
import unittest
from unittest.mock import Mock

from platforms.process import ProcessIdentity
from platforms.windows_ports import PortReservations, _parse_listeners, discover_listener
from platforms.windows_peer import observe_peer
from platforms.windows_cohort import CohortWindowsBackend
from platforms.windows_native import process_identity


class ListenerTests(unittest.TestCase):
    def setUp(self):
        self.expected = ProcessIdentity(1234, 5678, 'windows-filetime')
        self.rows = [('127.0.0.1', 28011, self.expected.pid)]

    def test_parser_and_truncation(self):
        addr, = struct.unpack('<I', socket.inet_aton('127.0.0.1'))
        row = (addr, socket.htons(28011), 0, 0, self.expected.pid)
        data = struct.pack('<13I', 2, 2, *row, 5, *row)
        self.assertEqual(_parse_listeners(data), tuple(self.rows))
        self.assertEqual(_parse_listeners(data[:-1]), ())

    def test_only_expected_listener(self):
        self.assertEqual(discover_listener(28011, expected=self.expected,
                                           rows=lambda: self.rows,
                                           identity=lambda pid: self.expected), self.expected)
        for rows in ([], self.rows * 2, [('0.0.0.0', 28011, 1234)],
                     [('127.0.0.1', 28011, 9876)],
                     self.rows + [('0.0.0.0', 28011, 9876)]):
            with self.subTest(rows=rows):
                self.assertIsNone(discover_listener(28011, expected=self.expected,
                                                   rows=lambda: rows,
                                                   identity=lambda pid: self.expected))

    def test_generation_and_table_drift(self):
        replaced = ProcessIdentity(1234, 5679, 'windows-filetime')
        self.assertIsNone(discover_listener(28011, expected=self.expected,
                                          rows=lambda: self.rows,
                                          identity=Mock(side_effect=[self.expected, replaced])))
        self.assertIsNone(discover_listener(28011, expected=self.expected,
                                          rows=Mock(side_effect=[self.rows, []]),
                                          identity=lambda pid: self.expected))

    def test_strict_adapter_is_observation_only_and_rechecks_listener(self):
        cohort = Mock()
        cohort.discover_owned_listener.return_value = self.expected
        cohort.classify_peer.return_value = (self.expected, 'owned')
        backend = CohortWindowsBackend(cohort, strict_discovery=True)
        connection = Mock(getpeername=Mock(return_value=('127.0.0.1', 28011)))
        self.assertTrue(backend.observation_only)
        self.assertFalse(backend.capabilities.managed_launch)
        self.assertEqual(backend.resolve_endpoint('28011').address, '28011')
        self.assertEqual(backend.peer_process_evidence(connection), (self.expected, True))
        cohort.discover_owned_listener.return_value = None
        self.assertIsNone(backend.resolve_endpoint('28011'))
        self.assertEqual(backend.peer_process_evidence(connection), (None, False))
        self.assertIsNone(backend.peer_pid(connection))

    def test_external_observation_never_owned(self):
        cohort = Mock()
        cohort.classify_peer.return_value = (self.expected, 'external')
        backend = CohortWindowsBackend(cohort, strict_discovery=True)
        self.assertEqual(backend.peer_process_evidence(Mock()), (self.expected, False))
        self.assertIsNone(backend.peer_pid(Mock()))


class ReservationTests(unittest.TestCase):
    def test_distinct_exclusive_ports_and_release(self):
        with PortReservations(2) as reservations:
            first, second = reservations.ports
            self.assertNotEqual(first, second)
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as other:
                with self.assertRaises(OSError):
                    other.bind(('127.0.0.1', first))
            reservations.release(first)
            self.assertEqual(reservations.ports, (second,))
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as other:
                other.bind(('127.0.0.1', first))
            with self.assertRaises(ValueError):
                reservations.release(first)
        self.assertEqual(reservations.ports, ())


@unittest.skipUnless(sys.platform == 'win32', 'native Windows required')
class NativeListenerTests(unittest.TestCase):
    def test_two_simultaneous_child_listeners(self):
        code = ('import socket,sys; s=socket.socket(); '
                's.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1); '
                's.bind(("127.0.0.1",int(sys.argv[1]))); s.listen(); '
                'c,_=s.accept(); c.sendall(b"!"); c.recv(1)')
        children, clients = [], []
        try:
            with PortReservations(2) as reservations:
                ports = reservations.ports
                for port in ports:
                    reservations.release(port)
                    child = subprocess.Popen([sys.executable, '-c', code, str(port)])
                    children.append(child)
                import time
                for port, child in zip(ports, children):
                    deadline = time.monotonic() + 5
                    while True:
                        try:
                            connection = socket.create_connection(('127.0.0.1', port), timeout=1)
                            break
                        except OSError:
                            if child.poll() is not None or time.monotonic() >= deadline:
                                raise
                            time.sleep(.05)
                    clients.append(connection)
                    self.assertEqual(connection.recv(1), b'!')
                    expected = process_identity(child.pid)
                    self.assertIsNotNone(expected)
                    self.assertEqual(discover_listener(port, expected=expected), expected)
                    self.assertEqual(observe_peer(connection), expected)
                self.assertIsNone(discover_listener(ports[0], expected=process_identity(children[1].pid)))
        finally:
            for connection in clients:
                connection.close()
            for child in children:
                if child.poll() is None:
                    child.terminate()
                child.wait(timeout=5)
