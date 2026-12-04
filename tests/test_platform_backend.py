import unittest
from unittest.mock import patch
from platforms import get_backend
from platforms.base import UnsupportedPlatformError
from hub.node import process_identity

class BackendTests(unittest.TestCase):
    def test_selection(self):
        self.assertTrue(get_backend('linux').capabilities.process_identity)
        self.assertTrue(get_backend('win32').capabilities.process_identity)
        with self.assertRaises(UnsupportedPlatformError):
            get_backend('unknown')
    def test_windows_unverified(self):
        self.assertIsNone(get_backend('win32').process_identity(0))
    def test_delegation(self):
        with patch('hub.node.get_backend') as backend:
            self.assertIs(process_identity(123), backend.return_value.process_identity.return_value)
            backend.return_value.process_identity.assert_called_once_with(123)

    def test_windows_skips_slots_without_loopback_listener(self):
        backend = get_backend('win32')
        rows = (('127.0.0.1', 28011, 10), ('0.0.0.0', 28012, 11), ('192.168.1.2', 28013, 12))
        with patch('platforms.windows_ports.listener_table', return_value=rows):
            self.assertEqual(backend.resolve_endpoint('28011').key, ('tcp', 28011))
            self.assertEqual(backend.resolve_endpoint('28012').key, ('tcp', 28012))
            self.assertIsNone(backend.resolve_endpoint('28013'))
            self.assertIsNone(backend.resolve_endpoint('28014'))
        # Unknown table: keep the previous connect-and-see behavior.
        with patch('platforms.windows_ports.listener_table', return_value=None):
            self.assertEqual(backend.resolve_endpoint('28014').key, ('tcp', 28014))

    def test_windows_rejects_unqualified_operations(self):
        backend = get_backend('win32')
        self.assertIsNone(backend.peer_pid(None))
        for name, args in [('connect', ('/tmp/pcsx2.sock',)),
                           ('resolve_endpoint', ('unix-dir:/tmp',)),
                           ('verify_peer', (None, 1)), ('launch', ([], None))]:
            with self.subTest(name=name), self.assertRaises(UnsupportedPlatformError):
                getattr(backend, name)(*args)

    def test_pine_injected_backend(self):
        from unittest.mock import Mock
        from pine_sol import Pine
        backend = Mock()
        backend.peer_pid.return_value = 123
        pine = Pine('28011', backend=backend)
        try:
            self.assertIs(pine._connect(), backend.connect.return_value)
            self.assertEqual(pine.connection_snapshot(), (1, 123))
            backend.connect.assert_called_once_with('28011')
        finally:
            pine.close()

    def test_hub_injected_backend(self):
        from unittest.mock import Mock
        from hub.manager import HubManager
        backend = Mock()
        backend.resolve_endpoint.return_value = None
        hub = HubManager(('28011',), backend=backend)
        try:
            hub.tick()
            backend.resolve_endpoint.assert_called_with('28011')
        finally:
            hub.close()

    def test_linux_profile_lock_conflict(self):
        import sys
        import tempfile
        from pathlib import Path
        if not sys.platform.startswith('linux'):
            self.skipTest('requires Linux flock')
        backend = get_backend()
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/'profile.lock'
            first = backend.lock_profile(path)
            try:
                with self.assertRaises(BlockingIOError):
                    backend.lock_profile(path)
            finally:
                backend.unlock_profile(first)
            backend.unlock_profile(backend.lock_profile(path))
