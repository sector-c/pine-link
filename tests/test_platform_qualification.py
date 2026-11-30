"""Host-independent safety contract and native-host smoke tests; no emulator."""
import io
import socket
import sys
import unittest
from unittest.mock import Mock, patch

from platforms import get_backend
from platforms.base import UnsupportedPlatformError
from hub.manager import HubManager
from pine_sol import receive


class QualificationTests(unittest.TestCase):
    def test_windows_terminal_extended_keys_are_not_reset(self):
        backend = get_backend('win32')
        for keys, expected in [(['r'], True), (['R'], True), (['x'], False),
                               (['\x00', 'r'], False), (['\xe0', 'r'], False)]:
            with self.subTest(keys=keys):
                console = Mock(kbhit=Mock(return_value=True), getwch=Mock(side_effect=keys))
                with patch('sys.stdin', Mock(isatty=Mock(return_value=True))), \
                     patch.dict(sys.modules, {'msvcrt': console}):
                    self.assertEqual(backend.reset_key(), expected)
                    self.assertEqual(console.getwch.call_count, len(keys))

    def test_windows_terminal_noninteractive_or_empty(self):
        backend = get_backend('win32')
        console = Mock(kbhit=Mock(return_value=False))
        with patch.dict(sys.modules, {'msvcrt': console}):
            with patch('sys.stdin', io.StringIO()):
                self.assertFalse(backend.reset_key())
            console.kbhit.assert_not_called()
            with patch('sys.stdin', Mock(isatty=Mock(return_value=True))):
                self.assertFalse(backend.reset_key())
            console.getwch.assert_not_called()

    def test_windows_private_permissions_fail_closed(self):
        backend = get_backend('win32')
        self.assertFalse(backend.capabilities.private_file_permissions)
        with self.assertRaises(UnsupportedPlatformError):
            backend.private_umask()
        with self.assertRaises(UnsupportedPlatformError):
            backend.restore_umask(0)

    def test_windows_unix_discovery_is_reported_without_opening_connection(self):
        backend = get_backend('win32')
        factory = Mock()
        hub = HubManager(('unix-dir:unsupported',), backend=backend, client_factory=factory)
        self.addCleanup(hub.close)
        hub.tick()
        self.assertIn('unavailable', hub.snapshot()[0].discovery_issue)
        factory.assert_not_called()

    def test_native_host_loopback_transport(self):
        backend = get_backend()
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(('127.0.0.1', 0))
            listener.listen(1)
            listener.settimeout(2)
            port = str(listener.getsockname()[1])
            self.assertEqual(backend.resolve_endpoint(port).key, ('tcp', int(port)))
            with backend.connect(port) as client:
                conn, address = listener.accept()
                with conn:
                    conn.settimeout(2)
                    self.assertEqual(address[0], '127.0.0.1')
                    client.sendall(b'ping')
                    self.assertEqual(receive(conn, 4), b'ping')
                    self.assertIsNone(backend.peer_pid(client))

    def test_native_host_capabilities(self):
        backend = get_backend()
        self.assertTrue(backend.capabilities.tcp_transport)
        self.assertEqual(backend.capabilities.private_file_permissions, sys.platform.startswith('linux'))
        if sys.platform == 'win32':
            self.assertFalse(backend.capabilities.managed_launch)
            self.assertFalse(backend.capabilities.peer_identity)
            self.assertTrue(backend.capabilities.profile_locking)
