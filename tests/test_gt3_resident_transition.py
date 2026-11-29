"""Host transition tests with real linked adapter and simulated owned peers."""
import json
from pathlib import Path
import shutil
import struct
import unittest
from types import SimpleNamespace

from hub.node import ProcessIdentity
from research.gt3 import managed_install as m
from research.gt3.build_guest import Arena, load_segment
from research.gt3.full_driver_plan import integration_plan
from research.gt3.mailbox_host import MAGIC
from research.gt3.resident_nodes import ResidentNode, FreshResidentCohort
from research.gt3.resident_transition import observe_boundary, rebind_fresh
from tests.test_gt3_disposable_supervisor import FakeProcess
from tests.test_gt3_resident_nodes import Client


@unittest.skipUnless(shutil.which('clang') and shutil.which('ld.lld'), 'MIPS build tools required')
class TransitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.arena = Arena(0x1801000, 0x8000)
        cls.elf = m.build_late_guest(cls.arena)
        _, cls.code = load_segment(cls.elf, cls.arena)
        stock = json.loads(Path(m.__file__).with_name('native-patch-plan.json').read_text())
        plan = integration_plan(cls.elf, stock, worker_entry='late-pfim')
        cls.hooks = tuple((int(h['address'],16),int(h['original'],16),int(h['proposed'],16)) for h in plan['hooks'])

    def setUp(self):
        self.nodes = []
        self.identities = {}
        for pid in range(1,5):
            p, process = Client(pid), FakeProcess()
            process.pid = pid
            self.identities[pid] = ProcessIdentity(pid,1,'boot')
            node = ResidentNode(p, process, explicitly_disposable=True, identity_provider=self.identities.get)
            node.plan = m.Prepared(p, SimpleNamespace(base=self.arena.base), self.elf, self.code, self.hooks)
            p.mem.update({a:new for a,old,new in self.hooks})
            p.mem.update({self.arena.base+4*i:word[0] for i,word in enumerate(struct.iter_unpack('<I',self.code))})
            node.state = 'staged'
            self.nodes.append(node)
        self.cohort = FreshResidentCohort(self.nodes[:2]); self.cohort.attach()
        self.addCleanup(self.cleanup)

    def cleanup(self):
        self.cohort.dispose()
        for n in self.nodes:
            if n.state != 'bound': n.dispose()

    def test_expand_contract_replace_retains_host_and_guids(self):
        a,b,c,d = self.nodes
        h = self.cohort.host; old = h.host.bus; guids = old.guids
        self.assertTrue(observe_boundary(self.cohort).pristine)
        # Polling before native activity moves initial STATUS into host queues.
        self.cohort.poll()
        self.assertTrue(observe_boundary(self.cohort).pristine)
        self.assertIs(self.cohort.host, h)
        rebind_fresh(self.cohort,(a,b,c)); self.assertTrue(old.closed)
        self.assertEqual(h.host.bus.guids[:2],guids)
        added = h.host.bus.guids[2]
        self.assertEqual(self.cohort.topology_revision,1)
        rebind_fresh(self.cohort,(a,c)); self.assertEqual(b.state,'staged')
        self.assertEqual(h.host.bus.guids,(guids[0],added))
        rebind_fresh(self.cohort,(a,c,d)); self.assertNotIn(h.host.bus.guids[2],guids+(added,))
        self.assertEqual(self.cohort.topology_revision,3)
        self.assertTrue(all(n.process.poll() is None for n in self.nodes))
        self.assertFalse(any(n.peer.writes for n in self.nodes))
        self.assertIs(self.cohort.host,h)
        self.assertEqual(self.cohort.supervisor.processes,(a.process,c.process,d.process))

    def test_used_adapter_rejected_even_when_host_idle(self):
        h=self.cohort.host; bus=h.host.bus
        for p in bus.peers: p.callbacks.clear()
        for n in self.nodes[:2]:
            mb=self.arena.mailbox
            n.peer.mem.update({mb:1,mb+4:8,mb+24:8,mb+0xb00:MAGIC,mb+0xb04:1,mb+0xb08:40})
            n.peer.mem.update({m.WATCHES[3][1]:2,m.WATCHES[4][1]:3})
        boundary=observe_boundary(self.cohort)
        self.assertTrue(boundary.host_idle);self.assertFalse(boundary.guest_drained)
        self.assertFalse(boundary.pristine)
        with self.assertRaisesRegex(m.InstallRejected,'fresh pre-RPC'):rebind_fresh(self.cohort,self.nodes[:3])
        self.assertIs(h.host.bus,bus);self.assertFalse(bus.closed)
        self.assertFalse(any(n.peer.writes for n in self.nodes))

    def test_guest_idle_is_not_native_reset_ack(self):
        for p in self.cohort.host.host.bus.peers:p.callbacks.clear()
        self.cohort.host.host.bus.generation=2
        boundary=observe_boundary(self.cohort)
        self.assertTrue(boundary.host_idle and boundary.guest_drained)
        self.assertFalse(boundary.pristine)

    def test_audit_distinguishes_queued_frame_and_retained_publication(self):
        h = self.cohort.host.host
        for peer in h.bus.peers:
            peer.callbacks.clear()
        mb = self.arena.mailbox
        p = self.nodes[0].peer
        p.mem.update({mb:1, mb+4:8, mb+8:0, mb+12:8, mb+16:0,
                      mb+20:0, mb+24:8})
        h.last[(0,0)] = 8
        h.bus.peers[0].queues[1].append((12, bytes(124)))
        before = observe_boundary(self.cohort)
        self.assertFalse(before.host_idle or before.guest_drained or before.pristine)
        self.assertEqual(before.details[0].queued_frame_sequences, ((0,()),(1,(12,))))
        self.assertEqual(before.details[0].pfim_publication, 'published-state-retained')
        self.assertEqual(before.details[0].outstanding, 0)
        self.assertEqual(before.details[0].active_lanes, ())
        h.bus._reset(-1)
        for peer in h.bus.peers:
            peer.callbacks.clear()
        after = observe_boundary(self.cohort)
        self.assertTrue(after.host_idle)
        self.assertFalse(after.guest_drained or after.pristine)
        self.assertEqual(after.details[0].queued_frame_sequences, ((0,()),(1,())))
        self.assertEqual(after.details[0].pfim_publication, 'published-state-retained')
        p.mem[mb+24] = 7
        self.assertEqual(observe_boundary(self.cohort).details[0].pfim_publication, 'unverified')
        self.assertFalse(any(n.peer.writes for n in self.nodes))

    def test_reject_unpaused_or_replaced_connection(self):
        a,b,c,d=self.nodes
        b.peer.status=0
        with self.assertRaises(m.InstallRejected):rebind_fresh(self.cohort,(a,b,c))
        b.peer.status=1;b.peer.epoch+=1
        with self.assertRaisesRegex(m.InstallRejected,'transport lost'):rebind_fresh(self.cohort,(a,b,c))
        b.peer.epoch-=1
        self.assertEqual(self.cohort.nodes,(a,b))

    def test_candidate_failure_leaves_old_cohort(self):
        a,b,c,d=self.nodes;old=self.cohort.host.host.bus
        c.peer.mem[self.arena.mailbox+4]=1
        with self.assertRaisesRegex(m.InstallRejected,'mailbox no longer fresh'):rebind_fresh(self.cohort,(a,b,c))
        self.assertIs(self.cohort.host.host.bus,old);self.assertFalse(old.closed)
        self.assertEqual(self.cohort.nodes,(a,b));self.assertEqual(c.state,'faulted')
        self.assertFalse(any(n.peer.writes for n in self.nodes))
