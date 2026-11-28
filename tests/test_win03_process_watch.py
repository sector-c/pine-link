"""WIN-03 process handle generation and cleanup contract tests (no Windows host needed)."""
import ctypes as c
import subprocess
import sys
from ctypes import wintypes as w
import unittest

from platforms.process import ProcessIdentity
from platforms.windows_process import open_process_watch, QUERY_AND_WAIT
from platforms import get_backend


class FakeKernel:
    def __init__(self):
        self.objects = {}
        self.current = {}
        self.next_handle = 500
        self.closed = []
        self.opens = []
        self.fail_close = False
        self.fail_wait = False

    def spawn(self, pid, ticks):
        self.current[pid] = (pid, ticks)
        self.objects[(pid, ticks)] = {'pid': pid, 'ticks': ticks, 'alive': True}

    def exit(self, pid):
        key = self.current.pop(pid, None)
        if key is not None:
            self.objects[key]['alive'] = False

    def OpenProcess(self, rights, inherit, pid):
        self.opens.append((rights, inherit, pid))
        key = self.current.get(pid)
        if key is None:
            return 0
        self.next_handle += 1
        self.objects[self.next_handle] = self.objects[key]
        return self.next_handle

    def GetProcessId(self, handle):
        return self.objects[handle]['pid']

    def WaitForSingleObject(self, handle, timeout):
        return 0xffffffff if self.fail_wait else (0x102 if self.objects[handle]['alive'] else 0)

    def GetProcessTimes(self, handle, creation, exit_time, kernel, user):
        ticks = self.objects[handle]['ticks']
        creation._obj.dwLowDateTime = ticks & 0xffffffff
        creation._obj.dwHighDateTime = ticks >> 32
        return 1

    def CloseHandle(self, handle):
        if self.fail_close:
            return 0
        self.closed.append(handle)
        return 1

    def lookup(self, pid):
        key = self.current.get(pid)
        return ProcessIdentity(pid, key[1], 'windows-filetime') if key else None


class WatchTests(unittest.TestCase):
    def setUp(self):
        self.kernel = FakeKernel()
        self.api = (c, w, self.kernel)

    def test_retained_handle_generation_and_pid_reuse(self):
        self.kernel.spawn(123, 0x1234567800000123)
        watch = open_process_watch(123, api=self.api)
        self.assertEqual(watch.identity, ProcessIdentity(123, 0x1234567800000123, 'windows-filetime'))
        self.assertEqual(watch.generation, 0x1234567800000123)
        self.assertFalse(watch.owned)
        self.assertEqual(watch.status(lookup=self.kernel.lookup), 'running')
        self.assertEqual(self.kernel.opens[0], (QUERY_AND_WAIT, False, 123))
        old = watch._handle
        self.kernel.exit(123)
        self.assertIsNone(watch.current())
        self.assertEqual(watch.status(lookup=self.kernel.lookup), 'exited')
        self.kernel.spawn(123, 0x1234567800000456)
        self.assertEqual(watch.status(lookup=self.kernel.lookup), 'replaced')
        self.assertIsNone(watch.current())
        self.assertIsNone(open_process_watch(123, api=self.api, expected=watch.identity))
        new = open_process_watch(123, api=self.api)
        self.assertNotEqual(new.identity, watch.identity)
        self.assertEqual(new.status(lookup=self.kernel.lookup), 'running')
        new.close()
        watch.close()
        watch.close()
        self.assertIn(old, self.kernel.closed)

    def test_invalid_and_failed_acquisition_closes_handle(self):
        self.assertIsNone(open_process_watch(True, api=self.api))
        self.assertIsNone(open_process_watch(0, api=self.api))
        self.assertIsNone(open_process_watch(0x100000000, api=self.api))
        self.assertIsNone(open_process_watch(123, api=self.api))
        self.kernel.spawn(123, 12345)
        self.assertIsNone(open_process_watch(123, api=self.api, expected=ProcessIdentity(123, 99, 'windows-filetime')))
        self.assertEqual(len(self.kernel.closed), 1)
        self.assertEqual(len(self.kernel.opens), 2)

    def test_close_only_releases_once_and_does_not_kill(self):
        self.kernel.spawn(3, 2020)
        watch = open_process_watch(3, api=self.api)
        self.assertIsNotNone(watch)
        with watch:
            self.assertEqual(watch.status(lookup=self.kernel.lookup), 'running')
        self.assertEqual(watch.status(lookup=self.kernel.lookup), 'closed')
        watch.close()
        self.assertEqual(len(self.kernel.closed), 1)
        self.assertEqual(self.kernel.lookup(3), ProcessIdentity(3, 2020, 'windows-filetime'))

    def test_wait_failure_is_not_misclassified_as_exit(self):
        self.kernel.spawn(33, 424242)
        watch = open_process_watch(33, api=self.api)
        self.kernel.fail_wait = True
        self.assertEqual(watch.status(lookup=lambda pid: None), 'unverified')
        self.kernel.fail_wait = False
        self.assertEqual(watch.status(lookup=self.kernel.lookup), 'running')
        watch.close()

    def test_simultaneous_independent_processes(self):
        self.kernel.spawn(21, 310)
        self.kernel.spawn(22, 311)
        a = open_process_watch(21, api=self.api)
        b = open_process_watch(22, api=self.api)
        self.assertNotEqual(a.identity, b.identity)
        self.kernel.exit(21)
        self.assertEqual(a.status(lookup=self.kernel.lookup), 'exited')
        self.assertEqual(b.status(lookup=self.kernel.lookup), 'running')
        a.close()
        b.close()
        self.assertEqual(len(self.kernel.closed), 2)

    def test_backend_watch_delegates_without_claiming_ownership(self):
        from unittest.mock import patch
        obj = object()
        with patch('platforms.windows_process.open_process_watch', return_value=obj) as fn:
            self.assertIs(get_backend('win32').watch_process(55, expected='generation'), obj)
            fn.assert_called_once_with(55, expected='generation')


@unittest.skipUnless(sys.platform == 'win32', 'requires native Windows')
class NativeWatchTests(unittest.TestCase):
    def test_two_live_children_then_exit_and_handle_cleanup(self):
        from platforms.windows_native import process_identity
        children = [subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
                    for _ in range(2)]
        watches = []
        try:
            for child in children:
                watch = open_process_watch(child.pid)
                self.assertIsNotNone(watch)
                watches.append(watch)
                self.assertEqual(watch.identity, process_identity(child.pid))
                self.assertFalse(watch.owned)
            self.assertNotEqual(watches[0].identity, watches[1].identity)
            for child in children:
                child.terminate()
                child.wait(timeout=10)
            for watch in watches:
                self.assertIsNone(watch.current())
                self.assertEqual(watch.status(), 'exited')
        finally:
            for child in children:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=10)
            for watch in watches:
                watch.close()
                self.assertTrue(watch.closed)


if __name__ == '__main__':
    unittest.main()
