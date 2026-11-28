"""No real child processes or guest writes."""
import subprocess
import unittest
from research.gt3.disposable_supervisor import (
    DisposableGt3Supervisor, State, SupervisorFault)


class FakeProcess:
    def __init__(self, *, stuck=False):
        self.code = None
        self.stuck=stuck
        self.terminated=0
        self.killed=0

    def poll(self):
        return self.code

    def terminate(self):
        self.terminated += 1
        if not self.stuck:
            self.code = -15

    def wait(self, timeout=None):
        if self.code is None:
            raise subprocess.TimeoutExpired('PCSX2',timeout)
        return self.code

    def kill(self):
        self.killed += 1
        self.code=-9


class Host:
    def __init__(self):
        self.closed=0
    def close_after_guest_disposal(self, *, all_guest_processes_exited=False):
        assert all_guest_processes_exited is True
        self.closed+=1


class FullHost:
    def __init__(self):
        self.closed=0
    def close_after_all_guest_processes_exit(self, *, verified_all_exited=False):
        assert verified_all_exited is True
        self.closed+=1


class Tests(unittest.TestCase):
    def test_resident_host_only_detached_after_all_guests_exit(self):
        h=Host();a,b=FakeProcess(),FakeProcess()
        s=DisposableGt3Supervisor(h,(a,b))
        s.check()
        self.assertEqual(h.closed,0)
        result=s.dispose()
        self.assertEqual(s.state,State.CLOSED)
        self.assertEqual(h.closed,1)
        self.assertEqual(a.terminated,1)
        self.assertEqual(b.terminated,1)
        self.assertFalse(result['native_arena_hot_free_performed'])

    def test_stuck_guest_is_killed_before_detach(self):
        h=FullHost()
        a,b=FakeProcess(stuck=True),FakeProcess()
        s=DisposableGt3Supervisor(h,(a,b))
        s.dispose()
        self.assertEqual(a.killed,1)
        self.assertEqual(h.closed,1)

    def test_transport_release_after_all_signals_before_detach(self):
        h=FullHost(); a,b=FakeProcess(stuck=True),FakeProcess(stuck=True)
        def release():
            self.assertEqual((a.terminated,b.terminated,h.closed),(1,1,0))
            a.code=b.code=0
        result=DisposableGt3Supervisor(h,(a,b),release_transport=release).dispose()
        self.assertEqual(result['exit_codes'],(0,0))
        self.assertEqual(result['forced_slots'],())
        self.assertIsNone(result['transport_release_error'])
        self.assertEqual(h.closed,1)

    def test_transport_failure_still_contains_processes(self):
        h=FullHost(); a,b=FakeProcess(stuck=True),FakeProcess(stuck=True)
        def release():
            raise OSError('close failed')
        result=DisposableGt3Supervisor(h,(a,b),release_transport=release).dispose()
        self.assertEqual(result['forced_slots'],(0,1))
        self.assertEqual(result['exit_codes'],(-9,-9))
        self.assertEqual(result['transport_release_error'],'OSError')
        self.assertEqual(h.closed,1)

    def test_unexpected_exit_faults_monitor_and_requires_disposal(self):
        h=Host()
        a,b=FakeProcess(),FakeProcess()
        s=DisposableGt3Supervisor(h,(a,b))
        a.code=1
        with self.assertRaisesRegex(SupervisorFault,'unexpectedly'):
            s.check()
        self.assertEqual(s.state,State.FAULTED)
        self.assertEqual(h.closed,0)
        s.dispose()
        self.assertEqual(h.closed,1)

    def test_host_fault_stops_new_work(self):
        h=Host();h.faulted=True
        s=DisposableGt3Supervisor(h,(FakeProcess(),FakeProcess()))
        with self.assertRaisesRegex(SupervisorFault,'host faulted'):
            s.check()

    def test_reject_duplicate_emulator_handle(self):
        a=FakeProcess()
        with self.assertRaises(ValueError):
            DisposableGt3Supervisor(Host(),(a,a))


if __name__=='__main__':
    unittest.main()
