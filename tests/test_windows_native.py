import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

from platforms import get_backend
from platforms.base import UnsupportedPlatformError
from platforms.process import ProcessIdentity


class WindowsContractTests(unittest.TestCase):
    def test_identity_delegation(self):
        backend = get_backend('win32')
        identity = ProcessIdentity(12, 34, 'windows-filetime')
        with patch('platforms.windows_native.process_identity', return_value=identity) as fn:
            self.assertEqual(backend.process_identity(12), identity)
            fn.assert_called_once_with(12)

    def test_lock_delegation(self):
        backend = get_backend('win32')
        handle = Mock()
        with patch('platforms.windows_native.lock_profile', return_value=handle) as fn:
            self.assertIs(backend.lock_profile('lock'), handle)
            fn.assert_called_once_with('lock')
        backend.unlock_profile(handle)
        handle.close.assert_called_once_with()

    def test_no_managed_admission(self):
        backend = get_backend('win32')
        self.assertFalse(backend.capabilities.managed_launch)
        self.assertFalse(backend.capabilities.peer_identity)
        self.assertFalse(backend.capabilities.private_file_permissions)
        with self.assertRaises(UnsupportedPlatformError):
            backend.launch([], None)


@unittest.skipUnless(sys.platform == 'win32', 'requires native Windows')
class WindowsIntegrationTests(unittest.TestCase):
    def test_live_identity_and_exit(self):
        backend = get_backend()
        me = backend.process_identity(os.getpid())
        self.assertIsNotNone(me)
        self.assertEqual(me, backend.process_identity(os.getpid()))
        with subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)']) as child:
            try:
                identity = backend.process_identity(child.pid)
                self.assertIsNotNone(identity)
                self.assertNotEqual(identity, me)
                self.assertEqual(identity, backend.process_identity(child.pid))
            finally:
                child.terminate()
                child.wait(timeout=10)
            self.assertIsNone(backend.process_identity(child.pid))

    def test_exclusive_lock_and_release(self):
        backend = get_backend()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'profile.lock'
            first = backend.lock_profile(path)
            try:
                with self.assertRaises(BlockingIOError):
                    backend.lock_profile(path)
                code = ('from platforms import get_backend; import sys; '
                        'get_backend().lock_profile(sys.argv[1])')
                result = subprocess.run([sys.executable, '-c', code, str(path)],
                                        capture_output=True, timeout=10)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(b'BlockingIOError', result.stderr)
            finally:
                backend.unlock_profile(first)
            backend.unlock_profile(first)
            backend.unlock_profile(backend.lock_profile(path))

    def test_reject_hardlinked_file(self):
        backend = get_backend()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'profile.lock'
            path.touch()
            os.link(path, Path(directory)/'alias')
            with self.assertRaises(ValueError):
                backend.lock_profile(path)
