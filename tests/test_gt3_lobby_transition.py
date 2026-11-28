"""Native-used host migration guards; real compiled adapter, simulated guest state."""
import struct
import unittest
from unittest.mock import patch

from engines.ee_rpc_relay import STATUS, RESET
from research.gt3 import managed_install as m
from research.gt3.lobby_transition import STATUS_BLOCK, rebind_lobby
from research.gt3.mailbox_host import MAGIC
from tests import test_gt3_resident_transition as base


@unittest.skipUnless(base.shutil.which('clang') and base.shutil.which('ld.lld'), 'MIPS tools required')
class LobbyTests(unittest.TestCase):
    setUpClass = classmethod(base.TransitionTests.setUpClass.__func__)
    setUp = base.TransitionTests.setUp
    cleanup = base.TransitionTests.cleanup

    def used(self):
        h = self.cohort.host.host
        h.bus.generation = 2
        h.callback_generation = 2
        h.submitted = h.completed = 22
        h.callbacks = 6
        for i, n in enumerate(self.cohort.nodes):
            h.bus.peers[i].callbacks.clear()
            key = id(h.peers[i])
            h.seen_magic[key] = h.ready[key] = True
            h.heartbeats[key] = 40
            h.last[(i,0)] = 11
            h._traffic[i]['pfim_requests'] = 11
            h._traffic[i]['pfim_completions_published'] = 11
            h._callback_traffic[i][STATUS] = 3
            mb = self.arena.mailbox
            n.peer.mem.update({mb:1,mb+4:11,mb+8:0,mb+12:8,mb+24:11,
                               mb+0xb00:MAGIC,mb+0xb04:1,mb+0xb08:42,mb+0xb10:1,mb+0xb14:21,
                               m.WATCHES[3][1]:2,m.WATCHES[4][1]:3})
            self.status(n,h.bus.topology(i)[:72])
        return h

    def status(self,node,data):
        node.peer.mem.update({STATUS_BLOCK+4*i:w[0] for i,w in enumerate(struct.iter_unpack('<I',data))})

    def ack(self, transition):
        h = self.cohort.host.host
        for i,n in enumerate(self.cohort.nodes):
            self.status(n,transition.expected[i])
            mb=self.arena.mailbox
            n.peer.mem.update({mb+0xb00:MAGIC,mb+0xb04:1,mb+0xb08:100,mb+0xb10:1,mb+0xb14:21})
            h.ready[id(h.peers[i])]=True
            h._callback_traffic[i][STATUS]+=1
        self.assertTrue(transition.check(self.cohort))

    def test_preserve_used_history_and_require_native_ack(self):
        old=self.used(); host=self.cohort.host; a,b,c,_=self.nodes
        transition=rebind_lobby(self.cohort,(a,b,c),operator_confirmed=True)
        self.assertIs(self.cohort.host,host)
        self.assertTrue(old.bus.closed)
        h=host.host
        self.assertEqual(h.last,{(0,0):11,(1,0):11})
        self.assertEqual(h.submitted,22);self.assertEqual(h.completed,22)
        self.assertEqual(h.bus.guids[:2],old.bus.guids)
        self.assertEqual(h.bus.generation,3)
        self.assertEqual([x.selector for x in h.bus.peers[0].callbacks],[RESET,STATUS])
        self.assertFalse(transition.check(self.cohort))
        self.assertEqual(a.peer.mem[self.arena.mailbox],1)
        self.assertFalse(any(n.peer.writes for n in self.nodes))
        self.ack(transition)

    def test_reject_unretired_control_or_frame_history(self):
        old=self.used();a,b,c,_=self.nodes
        a.peer.mem[self.arena.mailbox+24]=10
        with self.assertRaisesRegex(m.InstallRejected,'PFIM history'):
            rebind_lobby(self.cohort,(a,b,c),operator_confirmed=True)
        a.peer.mem[self.arena.mailbox+24]=11
        old._traffic[0]['pfis_requests']=1
        with self.assertRaisesRegex(m.InstallRejected,'control-only'):
            rebind_lobby(self.cohort,(a,b,c),operator_confirmed=True)
        self.assertIs(self.cohort.host.host,old);self.assertFalse(old.bus.closed)

    def test_reject_wrong_native_status(self):
        old=self.used();a,b,c,_=self.nodes
        a.peer.mem[STATUS_BLOCK]=0
        with self.assertRaisesRegex(m.InstallRejected,'not acknowledged'):
            rebind_lobby(self.cohort,(a,b,c),operator_confirmed=True)
        self.assertFalse(old.bus.closed)

    def test_pending_transition_rejects_resize_and_frame_poll(self):
        self.used();a,b,c,d=self.nodes
        transition=rebind_lobby(self.cohort,(a,b,c),operator_confirmed=True)
        with self.assertRaisesRegex(m.InstallRejected,'acknowledgement pending'):
            rebind_lobby(self.cohort,(a,b,d),operator_confirmed=True)
        b.peer.mem[self.arena.mailbox+0x500]=1
        with self.assertRaisesRegex(m.InstallRejected,'race activity'):
            self.cohort.poll()
        self.assertEqual(self.cohort.state,'closed')
        self.assertFalse(transition.acknowledged)

    def test_ack_timeout_disposes_all_members(self):
        self.used();a,b,c,_=self.nodes
        transition=rebind_lobby(self.cohort,(a,b,c),operator_confirmed=True)
        with patch('research.gt3.lobby_transition.time.monotonic',return_value=transition.deadline+1):
            with self.assertRaisesRegex(m.InstallRejected,'timeout'):transition.check(self.cohort)
        self.assertEqual(self.cohort.state,'closed')
        self.assertTrue(all(n.process.poll() is not None for n in (a,b,c)))
        self.assertIsNone(self.nodes[3].process.poll())
