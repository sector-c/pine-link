import os
import select
import socket
import sys
import tempfile
import time
import unittest
from pathlib import Path

from loco.pty_bridge import LoCoPTYBridge


@unittest.skipUnless(sys.platform == 'linux', 'Linux PTY only')
class PTYTransportTests(unittest.TestCase):
    def read_ready(self, source, want):
        buffer = bytearray()
        deadline = time.monotonic() + 1.0
        while len(buffer) < want and time.monotonic() < deadline:
            ready, _, _ = select.select([source], [], [], .1)
            if ready:
                data = source.recv(want-len(buffer)) if isinstance(source, socket.socket) else os.read(source, want-len(buffer))
                if not data:
                    break
                buffer.extend(data)
        return bytes(buffer)

    def test_bidirectional_binary_and_multiple_frames(self):
        with LoCoPTYBridge() as bridge:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                client.settimeout(1)
                client.connect(str(bridge.socket_path))
                reader = os.open(bridge.slave_path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
                try:
                    data = bytes.fromhex('02 07 10 00 00 00 31 03 25')
                    client.sendall(data[:3]); client.sendall(data[3:])
                    self.assertEqual(self.read_ready(reader, len(data)), data)
                    reply = bytes.fromhex('06 02 06 80 00 00 00 03 85')
                    os.write(reader, reply)
                    self.assertEqual(self.read_ready(client, len(reply)), reply)
                finally:
                    os.close(reader)

    def test_only_one_emulator_and_reconnect(self):
        with LoCoPTYBridge() as bridge:
            reader = os.open(bridge.slave_path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client1:
                    client1.connect(str(bridge.socket_path))
                    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as rejected:
                        rejected.connect(str(bridge.socket_path))
                        rejected.settimeout(.5)
                        self.assertEqual(rejected.recv(1), b'')
                    client1.sendall(b'abc')
                    self.assertEqual(self.read_ready(reader, 3), b'abc')
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client2:
                    time.sleep(.12)
                    client2.connect(str(bridge.socket_path))
                    client2.sendall(b'new')
                    self.assertEqual(self.read_ready(reader, 3), b'new')
            finally:
                os.close(reader)

    def test_two_cabinets_are_isolated(self):
        with LoCoPTYBridge() as first, LoCoPTYBridge() as second:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as a, socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as b:
                a.connect(str(first.socket_path)); b.connect(str(second.socket_path))
                ra = os.open(first.slave_path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
                rb = os.open(second.slave_path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
                try:
                    a.sendall(b'A'); b.sendall(b'B')
                    self.assertEqual(self.read_ready(ra, 1), b'A')
                    self.assertEqual(self.read_ready(rb, 1), b'B')
                    self.assertFalse(select.select([ra, rb], [], [], .05)[0])
                finally:
                    os.close(ra); os.close(rb)

    def test_refuses_to_replace_existing_path(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)/'existing.sock'
            p.write_text('leave alone')
            with self.assertRaises(FileExistsError):
                LoCoPTYBridge(p).start()
            self.assertEqual(p.read_text(), 'leave alone')

    def test_stop_cleans_up_endpoint(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)/'reader.sock'
            b = LoCoPTYBridge(p)
            b.start()
            self.assertTrue(p.is_socket())
            b.stop()
            self.assertFalse(p.exists())

if __name__ == '__main__':
    unittest.main()
