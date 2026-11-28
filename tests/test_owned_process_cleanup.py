import subprocess
import sys
import unittest
from unittest.mock import Mock

from platforms.process import stop_owned_processes


class CleanupTests(unittest.TestCase):
    def test_requests_all_stops_before_waiting(self):
        events = []
        class Child:
            returncode = None
            def __init__(self, name):
                self.name = name
            def poll(self):
                return self.returncode
            def terminate(self):
                events.append(('terminate', self.name))
            def wait(self, timeout):
                events.append(('wait', self.name))
                self.returncode = 0
        self.assertEqual(stop_owned_processes((Child('a'), Child('b'))), [0, 0])
        self.assertEqual(events, [('terminate', 'a'), ('terminate', 'b'), ('wait', 'a'), ('wait', 'b')])

    def test_failure_does_not_skip_other_child(self):
        failed = Mock(poll=Mock(return_value=None), terminate=Mock(side_effect=OSError('denied')),
                      wait=Mock(side_effect=subprocess.TimeoutExpired('child', 1)),
                      kill=Mock(side_effect=OSError('denied')))
        other = Mock(returncode=0)
        other.poll.side_effect = [None, 0, 0]
        with self.assertRaisesRegex(RuntimeError, 'owned process still running'):
            stop_owned_processes((failed, other), timeout=1)
        other.terminate.assert_called_once_with()
        failed.kill.assert_called_once_with()

    def test_native_direct_child_cleanup(self):
        children = []
        try:
            for _ in range(2):
                children.append(subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)']))
            codes = stop_owned_processes(children, timeout=5)
            self.assertEqual(codes, [p.poll() for p in children])
            self.assertTrue(all(code is not None for code in codes))
        finally:
            for p in children:
                if p.poll() is None:
                    p.kill()
                p.wait(timeout=5)
