"""Independent staged adapter lifecycle; simulated process and guest memory."""
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

from hub.node import ProcessIdentity
from research.gt3 import resident_nodes as r
from research.gt3 import managed_install as m
from research.gt3.hook_transaction import IDENTITY
from tests.test_gt3_managed_install import Peer
from tests.test_gt3_disposable_supervisor import FakeProcess


class Client(Peer):
    def __init__(self, pid):
        super().__init__()
        self.pid, self.epoch, self.pinned = pid, 1, True
        self.status = 1
        self.mem.update(dict(m.SIGNATURES))
        self.mem.update({a: v for (_,a),v in zip(m.WATCHES,(0,1,0,0,0))})
        self.mem.update({0x1801000-8:0xffffffff, 0x1801000-4:0xffffffff})

    def info(self): return IDENTITY,self.status
    def connection_snapshot(self): return self.epoch,self.pid
    def connection_is_pinned(self, epoch): return self.pinned and epoch == self.epoch


class ResidentTests(unittest.TestCase):
    def setUp(self):
        self.peers = tuple(Client(i) for i in (1,2,3))
        self.procs = tuple(FakeProcess() for _ in self.peers)
        for p,c in zip(self.procs,self.peers): p.pid=c.pid
        self.identities = {p.pid:ProcessIdentity(p.pid,1,'boot') for p in self.procs}
        self.plans = {p: m.Prepared(p,SimpleNamespace(base=0x1801000),b'elf',b'\x01\0\0\0',((0x100000,0,1),)) for p in self.peers}
        self.preflight=Mock(side_effect=lambda p,*_:self.plans[p])
        for target,kwargs in ((m,{'_preflight':self.preflight,'apply_general':Mock()}),(r,{'verified_pfim_entry':Mock()})):
            patcher=patch.multiple(target,**kwargs);patcher.start();self.addCleanup(patcher.stop)
        self.host=Mock(faulted=False)
        self.host.stage.value='active'
        self.host.status.return_value={'native_workers_ready':[False,False]}
        p=patch.object(m,'FullResidentHost',return_value=self.host);self.factory=p.start();self.addCleanup(p.stop)

    def node(self,i,**kwargs):
        return r.ResidentNode(self.peers[i],self.procs[i],explicitly_disposable=True,
                              identity_provider=self.identities.get,**kwargs)

    def test_independent_stage_and_one_time_attach(self):
        a=self.node(0).prepare().stage()
        self.assertEqual(a.state,'staged');self.assertTrue(a.verify_staged())
        self.assertFalse(self.peers[1].writes or self.peers[2].writes)
        self.factory.assert_not_called()
        b=self.node(1).prepare().stage()
        writes=[list(p.writes) for p in self.peers]
        cohort=r.FreshResidentCohort((a,b));duplicate=r.FreshResidentCohort((a,b));cohort.attach()
        with self.assertRaises(m.InstallRejected): duplicate.attach()
        self.assertTrue(all(p.poll() is None for p in self.procs))
        self.assertEqual((a.state,b.state),('bound','bound'))
        self.assertEqual(writes,[p.writes for p in self.peers])
        with self.assertRaises(m.InstallRejected): a.dispose()
        with self.assertRaises(m.InstallRejected): r.FreshResidentCohort((a,b))
        c=self.node(2).prepare().stage()
        self.assertTrue(c.verify_staged());cohort.poll();self.host.poll.assert_called_once()
        self.assertEqual(writes[:2],[p.writes for p in self.peers[:2]])
        c.dispose();self.assertIsNone(self.procs[0].poll());self.assertIsNone(self.procs[1].poll())
        cohort.dispose();self.assertEqual([n.state for n in (a,b,c)],['disposed']*3)
        self.host.close_after_all_guest_processes_exit.assert_called_once_with(verified_all_exited=True)

    def test_bad_process_or_unpinned_connection_rejected(self):
        self.peers[0].pinned=False
        with self.assertRaisesRegex(m.InstallRejected,'pinned'): self.node(0)
        self.peers[0].pinned=True;self.peers[0].pid=99
        with self.assertRaisesRegex(m.InstallRejected,'peer process'): self.node(0)
        self.assertFalse(self.peers[0].writes)

    def test_modified_mailbox_rejects_attach_and_disposes(self):
        a,b=(self.node(i).prepare().stage() for i in (0,1))
        self.peers[1].mem[0x1802000+4]=1
        with self.assertRaisesRegex(m.InstallRejected,'mailbox no longer fresh'):
            r.FreshResidentCohort((a,b)).attach()
        self.factory.assert_not_called()
        self.assertTrue(all(p.poll() is not None for p in self.procs[:2]))
        self.assertIsNone(self.procs[2].poll())

    def test_lost_pause_or_generation_before_stage_no_write(self):
        a=self.node(0).prepare();self.peers[0].status=0
        with self.assertRaises(m.InstallRejected): a.stage()
        b=self.node(1).prepare();self.peers[1].epoch=2
        with self.assertRaisesRegex(m.InstallRejected,'transport lost'): b.stage()
        self.assertFalse(self.peers[0].writes or self.peers[1].writes)

    def test_staging_failure_disposes_only_own_process(self):
        a=self.node(0).prepare()
        with patch.object(m,'apply_general',side_effect=OSError('uncertain')):
            with self.assertRaisesRegex(OSError,'uncertain'):a.stage()
        self.assertEqual(a.state,'disposed');self.assertIsNotNone(self.procs[0].poll())
        self.assertTrue(all(p.poll() is None for p in self.procs[1:]))

    def test_reset_same_process_and_socket_rejects_staged_node(self):
        # Observed on stock PCSX2: reset restores RAM while PID and socket
        # identity remain unchanged. Neither pinning nor process liveness
        # alone establishes that the installed resident still exists.
        node=self.node(0).prepare().stage()
        node._check(paused=False)
        base=node.plan.allocation.base
        self.peers[0].mem[base]=0
        with self.assertRaisesRegex(m.InstallRejected,'resident guest lost'):
            node._check(paused=False)
        self.assertIsNone(self.procs[0].poll())
        self.assertEqual(self.peers[0].connection_snapshot(), (node.epoch,self.procs[0].pid))

    def test_restored_native_hook_same_socket_rejects_live_cohort(self):
        a,b=(self.node(i).prepare().stage() for i in (0,1))
        cohort=r.FreshResidentCohort((a,b));cohort.attach()
        self.peers[0].mem[a.plan.hooks[0][0]]=a.plan.hooks[0][1]
        with self.assertRaisesRegex(m.InstallRejected,'resident guest lost'):
            cohort.poll()
        self.assertTrue(all(p.poll() is not None for p in self.procs[:2]))

    def test_group_preflight_failure_prevents_all_writes(self):
        self.preflight.side_effect=(self.plans[self.peers[0]],m.InstallRejected('second preflight failed'))
        inst=r.StagedGt3Installation(self.peers[:2],self.procs[:2],explicitly_disposable=True,identity_provider=self.identities.get)
        with self.assertRaisesRegex(m.InstallRejected,'second preflight failed'):inst.install()
        self.assertEqual(inst.state,'closed');self.assertFalse(any(p.writes for p in self.peers))
        self.factory.assert_not_called()

    def test_factory_compatible_and_generation_loss(self):
        inst=r.StagedGt3Installation(self.peers[:2],self.procs[:2],explicitly_disposable=True,identity_provider=self.identities.get)
        inst.install();inst.poll();self.host.poll.assert_called_once()
        self.peers[0].epoch+=1
        with self.assertRaisesRegex(m.InstallRejected,'transport lost'):inst.poll()
        self.assertEqual(inst.state,'closed');self.assertTrue(all(p.poll() is not None for p in self.procs[:2]))
        self.assertIsNone(self.procs[2].poll())

if __name__=='__main__':unittest.main()
