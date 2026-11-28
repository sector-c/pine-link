import os
import socket
import struct
import subprocess
import sys
import unittest
from unittest.mock import Mock

from platforms.process import ProcessIdentity
from platforms.windows_peer import _parse_table, observe_peer


class PeerEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.local = ('127.0.0.1', 40001)
        self.remote = ('127.0.0.1', 28011)
        self.pid = 1234
        self.identity = ProcessIdentity(self.pid, 5678, 'windows-filetime')
        self.connection = Mock(family=socket.AF_INET, type=socket.SOCK_STREAM,
                               getsockname=Mock(return_value=self.local),
                               getpeername=Mock(return_value=self.remote))
        self.rows = [(*self.local, *self.remote, os.getpid()), (*self.remote, *self.local, self.pid)]

    def test_table_parses_only_established_rows(self):
        addr = struct.unpack('<I', socket.inet_aton('127.0.0.1'))[0]
        row = (addr, socket.htons(28011), addr, socket.htons(40001), self.pid)
        data = struct.pack('<I12I', 2, 2, *row, 5, *row)
        self.assertEqual(_parse_table(data), (( *self.remote, *self.local, self.pid),))
        self.assertEqual(_parse_table(data[:-1]), ())
        self.assertEqual(_parse_table(b'\xff\xff\xff\xff'), ())

    def test_exact_connected_tuple_and_identity(self):
        self.assertEqual(observe_peer(self.connection, rows=lambda: self.rows,
                                      identity=lambda pid: self.identity), self.identity)

    def test_ambiguous_missing_or_wrong_local_owner(self):
        for rows in (self.rows[1:], self.rows[:1], self.rows + self.rows[1:],
                     [(*self.local, *self.remote, 777), self.rows[1:]]):
            with self.subTest(rows=rows):
                self.assertIsNone(observe_peer(self.connection, rows=lambda: rows,
                                               identity=lambda pid: self.identity))

    def test_connection_or_identity_changes(self):
        cases = [(Mock(side_effect=[self.rows, self.rows[:1]]), lambda pid: self.identity),
                 (lambda: self.rows, Mock(side_effect=[self.identity, ProcessIdentity(self.pid, 9, 'windows-filetime')])),
                 (lambda: self.rows, lambda pid: None)]
        for rows, identity in cases:
            with self.subTest(rows=rows):
                self.assertIsNone(observe_peer(self.connection, rows=rows, identity=identity))
        self.connection.getpeername.return_value = ('192.0.2.1', 28011)
        self.assertIsNone(observe_peer(self.connection, rows=lambda: self.rows, identity=lambda pid: self.identity))


@unittest.skipUnless(sys.platform == 'win32', 'requires native Windows')
class NativePeerTests(unittest.TestCase):
    def test_owned_loopback_child(self):
        code = ('import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); s.listen(); '
                'print(s.getsockname()[1],flush=True); c,_=s.accept(); '
                'c.sendall(b"!"); c.recv(1)')
        with subprocess.Popen([sys.executable, '-c', code], stdout=subprocess.PIPE, text=True) as child:
            try:
                port = int(child.stdout.readline())
                with socket.create_connection(('127.0.0.1', port), timeout=5) as client:
                    self.assertEqual(client.recv(1), b'!')
                    result = observe_peer(client)
                    self.assertIsNotNone(result)
                    self.assertEqual(result.pid, child.pid)
            finally:
                if child.poll() is None:
                    child.terminate()
                child.wait(timeout=5)
