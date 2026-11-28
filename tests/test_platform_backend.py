"""Backend contract tests use no emulator, guest image or writable attachment."""
import io
import socket
import unittest
from unittest.mock import Mock, patch

from platforms import Capability, UnsupportedCapability, get_backend
from pine_go import Pine


class PlatformContractTests(unittest.TestCase):
    def test_selection_and_capabilities(self):
        linux, windows, other = (get_backend(p) for p in ('linux', 'win32', 'other'))
        self.assertEqual((linux.name, windows.name, other.name), ('linux', 'windows', 'unsupported'))
        self.assertTrue(linux.supports(Capability.PROCESS_IDENTITY, Capability.PROFILE_LOCK))
        self.assertTrue(windows.supports(Capability.LOCAL_TCP, Capability.TERMINAL_RESET))
        self.assertFalse(windows.supports(Capability.PROCESS_IDENTITY, Capability.MANAGED_LAUNCH))
        for backend in (windows, other):
            self.assertIsNone(backend.process_identity(1))
            self.assertIsNone(backend.peer_pid(None))
            with self.assertRaises(UnsupportedCapability):
                backend.verify_owned_peer(None, None, '', None)
            with self.assertRaises(UnsupportedCapability):
                backend.lock_profile('unused')
            with self.assertRaises(UnsupportedCapability):
                backend.launch(['unused'])
            with self.assertRaises(UnsupportedCapability):
                backend.connect_unix('unused')

    def test_loopback_transport_and_no_peer_identity(self):
        for platform in ('linux', 'win32', 'other'):
            with self.subTest(platform=platform), socket.socket() as server:
                server.bind(('127.0.0.1', 0))
                server.listen(1)
                server.settimeout(2)
                backend = get_backend(platform)
                with backend.connect(str(server.getsockname()[1])) as client:
                    conn, _ = server.accept()
                    with conn:
                        self.assertIsNone(backend.peer_pid(client))
                        self.assertEqual(client.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY), 1)

    def test_pine_uses_injected_backend_without_changing_epoch(self):
        backend = Mock()
        stream = backend.connect.return_value
        backend.peer_pid.return_value = 42
        pine = Pine('28011', backend=backend)
        self.assertIsNone(pine.connection_snapshot())
        self.assertIs(pine._connect(), stream)
        backend.connect.assert_called_once_with('28011', timeout=2)
        self.assertEqual(pine.connection_snapshot(), (1, 42))
        pine.pin_connection(1)
        pine.close()
        with self.assertRaises(RuntimeError):
            pine._connect()
        backend.connect.assert_called_once()

    def test_noninteractive_terminal(self):
        for platform in ('linux', 'win32', 'other'):
            self.assertFalse(get_backend(platform).reset_key(io.StringIO()))

    def test_socket_connection_failure_closes_handle(self):
        with patch('platforms.transport.socket.socket') as factory:
            sock = factory.return_value
            sock.connect.side_effect = OSError('unavailable')
            with self.assertRaises(OSError):
                get_backend('win32').connect('28011')
            sock.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
