"""Real socketpair test: concurrent callers must not interleave PINE frames."""
import socket
import struct
import threading
import time
import unittest

from research.gt3.live_native_alloc import Pine, ProbeFailure


class PineSerializationTests(unittest.TestCase):
    def test_concurrent_memory_queries_share_one_ordered_response_stream(self):
        client, server = socket.socketpair()
        client.settimeout(4)
        server.settimeout(4)
        peer = Pine.__new__(Pine)
        peer.sock = client
        peer.closed = False
        peer._io_lock = threading.RLock()
        total = 5 * 20
        server_errors = []

        def exactly(n):
            chunks = bytearray()
            while len(chunks) < n:
                fragment = server.recv(n - len(chunks))
                if not fragment:
                    raise EOFError('client closed before reply')
                chunks += fragment
            return bytes(chunks)

        def service():
            try:
                for _ in range(total):
                    length, = struct.unpack('<I', exactly(4))
                    self.assertEqual(length, 9)
                    command, addr = struct.unpack('<BI', exactly(5))
                    self.assertEqual(command, 2)
                    payload = struct.pack('<I', 9) + b'\x00' + struct.pack('<I', addr)
                    server.sendall(payload[:5])
                    time.sleep(0.001)
                    server.sendall(payload[5:])
            except BaseException as exc:
                server_errors.append(exc)

        responder = threading.Thread(target=service, daemon=True)
        responder.start()
        results = []
        errors = []

        def client_thread(i):
            try:
                for j in range(20):
                    addr = 0x10000 + i * 100 + j
                    self.assertEqual(peer.words((addr,)), (addr,))
                    results.append(addr)
            except BaseException as exc:
                errors.append(exc)

        threads = [threading.Thread(target=client_thread, args=(i,)) for i in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=8)
        responder.join(timeout=8)
        peer.close()
        server.close()
        self.assertFalse(any(t.is_alive() for t in threads))
        self.assertFalse(responder.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(server_errors, [])
        self.assertEqual(len(results), total)

    def test_closed_peer_refuses_new_request(self):
        client, server = socket.socketpair()
        peer = Pine.__new__(Pine)
        peer.sock = client
        peer.closed = False
        peer._io_lock = threading.RLock()
        peer.close()
        with self.assertRaisesRegex(ProbeFailure, 'already closed'):
            peer.words((0x100000,))
        server.close()


if __name__ == '__main__':
    unittest.main()
