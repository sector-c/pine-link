"""Offline lifecycle orchestration; no real PCSX2 or guest writes."""
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

from research.gt3 import managed_install as m
from research.gt3.hook_transaction import IDENTITY
from tests.test_gt3_disposable_supervisor import FakeProcess


class Peer:
    def __init__(self):
        self.mem={}
        self.writes=[]
    def info(self):
        return IDENTITY,1
    def words(self,addresses):
        return tuple(self.mem.get(a,0) for a in addresses)
    def block(self,address,count):
        return b''.join(self.mem.get(a,0).to_bytes(4,'little')
                        for a in range(address,address+count,4))
    def write_words(self,rows):
        rows=tuple(rows)
        self.writes.extend(rows)
        self.mem.update(rows)


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.peers=(Peer(),Peer())
        self.processes=(FakeProcess(),FakeProcess())
        self.session=m.ManagedGt3Installation(self.peers,self.processes,
                                                explicitly_disposable=True)
        self.hooks=((0x100000,0,1),)
        self.plans=tuple(m.Prepared(p,SimpleNamespace(base=0x1801000),b'elf',
                                    b'\x01\0\0\0',self.hooks) for p in self.peers)

    def test_second_preflight_failure_disposes_without_writes(self):
        with patch.object(m,'_preflight',side_effect=(self.plans[0],
                          m.InstallRejected('second peer rejected'))):
            with self.assertRaisesRegex(m.InstallRejected,'second peer rejected'):
                self.session.install()
        self.assertEqual(self.session.state,'closed')
        self.assertTrue(all(p.poll() is not None for p in self.processes))
        self.assertTrue(all(not p.writes for p in self.peers))

    def test_partial_allocation_failure_disposes_without_rollback(self):
        host=Mock()
        with patch.object(m,'_preflight',side_effect=self.plans), \
             patch.object(m,'FullResidentHost',return_value=host), \
             patch.object(m,'apply_general',side_effect=OSError('write uncertain')):
            with self.assertRaisesRegex(OSError,'write uncertain'):
                self.session.install()
        self.assertTrue(all(p.poll() is not None for p in self.processes))
        host.close_after_all_guest_processes_exit.assert_called_once_with(verified_all_exited=True)
        host.attach_while_paused.assert_not_called()
        self.assertTrue(all(not p.writes for p in self.peers))

    def test_success_and_disposal_leave_no_hot_restore(self):
        host=Mock()
        host.stage.value='active'
        host.faulted=False
        with patch.object(m,'_preflight',side_effect=self.plans), \
             patch.object(m,'FullResidentHost',return_value=host), \
             patch.object(m,'apply_general'):
            self.session.install()
        self.assertEqual(self.session.state,'resident')
        host.attach_while_paused.assert_called_once()
        self.session.poll()
        host.poll.assert_called_once()
        writes=[list(p.writes) for p in self.peers]
        result=self.session.dispose()
        self.assertFalse(result['native_arena_hot_free_performed'])
        self.assertEqual(writes,[p.writes for p in self.peers])
        self.assertTrue(all(p.poll() is not None for p in self.processes))
        self.assertEqual(self.session.state,'closed')
        with self.assertRaises(m.InstallRejected):
            self.session.install()

    def test_managed_raw_policy_disables_key_rewrites(self):
        peers=(Peer(),Peer());procs=(FakeProcess(),FakeProcess())
        session=m.ManagedGt3Installation(peers,procs,explicitly_disposable=True,
                                         key_policy='raw')
        host=Mock()
        plans=tuple(m.Prepared(p,SimpleNamespace(base=0x1801000),b'elf',
                               bytes(4),self.hooks) for p in peers)
        with (
            patch.object(m,'_preflight',side_effect=plans),
            patch.object(m,'FullResidentHost',return_value=host) as factory,
            patch.object(m,'apply_general'),
        ):
            session.install()
        self.assertIs(factory.call_args.kwargs['coalesce_observed_key'],False)
        self.assertIsNone(factory.call_args.kwargs['key_refresh_seconds'])
        session.dispose()

    def test_invalid_original_key_policy_rejected_before_io(self):
        with self.assertRaisesRegex(m.InstallRejected,'key policy'):
            m.ManagedGt3Installation(self.peers,self.processes,
                                     explicitly_disposable=True,key_policy='guess')

    def test_requires_disposable_ownership(self):
        with self.assertRaises(m.InstallRejected):
            m.ManagedGt3Installation(self.peers,self.processes)


if __name__=='__main__':
    unittest.main()
