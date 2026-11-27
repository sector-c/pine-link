"""Socket-level regression tests using a persistent, single-client PINE stub."""
import socket
import struct
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pine_client import Pine, W, receive


class Server:
    def __init__(self):
        self.listener = socket.socket()
        self.listener.bind(('127.0.0.1', 0))
        self.listener.listen()
        self.listener.settimeout(.1)
        self.port = self.listener.getsockname()[1]
        self.stop = threading.Event()
        self.accepts = 0
        self.requests = []
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        while not self.stop.is_set():
            try:
                conn, _ = self.listener.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            self.accepts += 1
            with conn:
                conn.settimeout(.5)
                try:
                    while not self.stop.is_set():
                        n = struct.unpack('<I', receive(conn, 4))[0]
                        cmd = receive(conn, n-4)
                        self.requests.append(cmd)
                        if cmd[0] == 6:
                            break  # Simulate guest write executed, reply lost.
                        if cmd == b'bad':
                            conn.sendall(struct.pack('<I', 4))
                            break
                        if cmd == b'reject':
                            conn.sendall(struct.pack('<IB', 5, 255))
                            break
                        if cmd == b'short':
                            conn.sendall(struct.pack('<IB', 9, 0))
                            break
                        payload = cmd[1:]  # Echo read address as value.
                        conn.sendall(struct.pack('<IB', 5+len(payload), 0)+payload)
                except (OSError, EOFError):
                    pass

    def close(self):
        self.stop.set()
        self.listener.close()
        self.thread.join(2)


class PersistentPineTests(unittest.TestCase):
    def setUp(self):
        self.server = Server()
        self.addCleanup(self.server.close)
        self.p = Pine(self.server.port)
        self.addCleanup(self.p.close)

    def test_reuse_and_concurrent_exchanges(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(list(pool.map(self.p.read, range(4000))), list(range(4000)))
        self.assertEqual(self.server.accepts, 1)
        self.assertEqual(len(self.server.requests), 4000)

    def test_close_reconnect(self):
        self.assertEqual(self.p.read(1), 1)
        self.p.close()
        self.p.close()
        self.assertEqual(self.p.read(2), 2)
        self.assertEqual(self.server.accepts, 2)

    def test_lost_write_reply_never_replayed(self):
        cmd = W(0x1000, 1)
        with self.assertRaises(EOFError):
            self.p.call(cmd)
        self.assertIsNone(self.p._socket)
        self.assertEqual(self.p.read(7), 7)
        self.assertEqual(self.server.requests.count(cmd), 1)
        self.assertEqual(self.server.accepts, 2)

    def test_bad_reply_closes_stream(self):
        for cmd, error in ((b'bad', RuntimeError), (b'reject', RuntimeError),
                           (b'short', EOFError)):
            with self.assertRaises(error):
                self.p.call(cmd)
            self.assertIsNone(self.p._socket)
            self.assertEqual(self.p.read(42), 42)
        self.assertEqual(self.server.accepts, 4)


if __name__ == '__main__':
    unittest.main()
