"""Detached migration rehearsal with simulated owned peers, never live GT3."""
from dataclasses import replace
from unittest.mock import patch
import struct
import unittest

from engines.ee_rpc_relay import RESET, STATUS, selector
from research.gt3 import managed_install as m
from research.gt3.mailbox_host import MailboxHost, MAGIC
from research.gt3.post_frame_transition import AckSample, prepare_post_frame_plan, rebind_post_frame_control
from research.gt3.resident_transition import NodeObservation, rebind_fresh
from tests import test_gt3_resident_transition as base
from tests import test_gt3_lobby_transition as lobby
from tests.test_gt3_mailbox_host import Fake
from tests.test_gt3_menu import row
from hub.gt3_menu import IDENTITY


class ProvenanceTests(unittest.TestCase):
    def test_same_batch_completed_frame_then_reset_is_never_published(self):
        a,b = Fake(),Fake()
        host = MailboxHost((a,b))
        a.request(1,1,selector(0,1),b'A'*124)
        b.request(0,1,0x40000000,b'')
        with self.assertRaisesRegex(RuntimeError,'stale PFIS completion'):
            host.step()
        self.assertTrue(host.faulted and host.bus.closed)
        self.assertFalse(a.writes or b.writes)
        self.assertEqual(host.active_generation,{})

    def test_pending_frame_reset_publishes_explicit_cancel_not_success(self):
        a,b = Fake(),Fake()
        host = MailboxHost((a,b))
        # Require both members so peer A cannot complete sequence 2 alone.
        for i,p in enumerate(host.bus.peers):
            p.members.update((0,1))
        a.request(1,1,selector(1,2),b'A'*124)
        host.step()
        self.assertEqual(a.read(a.layout.slots[1]+24),0)
        b.request(0,1,0x40000000,b'')
        host.step()
        self.assertEqual(a.read(a.layout.slots[1]+24),1)
        self.assertEqual(a.read(a.layout.slots[1]+20),0xffffffff)
        self.assertEqual(host._traffic[0]['pfis_cancelled_replies'],1)
        self.assertEqual(host._traffic[0]['pfis_frames_submitted'],0)
        self.assertEqual(host.active_generation,{})

    def test_post_ack_batch_identifies_reset_and_pfis_before_any_publication(self):
        from contextlib import redirect_stderr
        import io
        from research.gt3.post_frame_transition import PostFrameControlBus
        a,b=Fake(),Fake()
        bus=PostFrameControlBus((b'PINE0001',b'PINE0002'),3)
        bus.native_acknowledged=True
        host=MailboxHost((a,b),bus=bus)
        a.request(0,12,0x40000000,b'')
        b.request(1,486,selector(0,486),b'X'*124)
        output=io.StringIO()
        with redirect_stderr(output), self.assertRaisesRegex(RuntimeError,'control epoch rejects'):
            host.step()
        self.assertEqual(tuple(f.kind for f in bus.first_faults),
                         ('native-RESET-request','fresh-PFIS-request'))
        self.assertEqual(tuple(f.request_id for f in bus.first_faults),(12,486))
        self.assertIn('POST_FRAME_FAULT',output.getvalue())
        self.assertIn('"acknowledged":true',output.getvalue())
        self.assertEqual(host.submitted,0)
        self.assertFalse(a.writes or b.writes)
        self.assertTrue(host.faulted and bus.closed)

    def test_real_host_admission_records_native_reset_after_pfis(self):
        a,b = Fake(),Fake()
        host = MailboxHost((a,b))
        a.request(1,1,selector(0,1),b'A'*124)
        b.request(1,1,selector(0,1),b'B'*124)
        host.step()
        self.assertEqual(host.last_pfis_generation,[0,0])
        self.assertIsNone(host.last_native_reset_generation)
        a.request(0,1,0x40000000,b'')
        host.step()
        self.assertEqual(host.last_native_reset_generation,1)
        self.assertEqual(host.last_pfis_generation,[0,0])
        self.assertEqual(host.traffic_snapshot()['last_native_reset_generation'],1)
        b.request(1,2,selector(0,1),b'C'*124)
        host.step()
        self.assertEqual(host.last_pfis_generation,[0,1])
        self.assertEqual(host.traffic_snapshot()['last_pfis_generation'],[0,1])


@unittest.skipUnless(base.shutil.which('clang') and base.shutil.which('ld.lld'), 'MIPS tools required')
class PostFrameTests(unittest.TestCase):
    setUpClass = classmethod(base.TransitionTests.setUpClass.__func__)
    setUp = base.TransitionTests.setUp
    cleanup = base.TransitionTests.cleanup
    status = lobby.LobbyTests.status

    def source(self):
        # Reproduce the shape of the retained live Arcade audit, using
        # synthetic request IDs/worker state (not replay of raw guest data).
        h = lobby.LobbyTests.used(self)
        h.bus.generation = h.callback_generation = 3
        h.last_native_reset_generation = 3
        h.last_pfis_generation = [0]*len(self.cohort.nodes)
        for i,n in enumerate(self.cohort.nodes):
            mb = self.arena.mailbox + 0x500
            n.peer.mem.update({mb:0,mb+4:9383,mb+8:selector(1,9383),
                               mb+12:124,mb+16:992,mb+20:0,mb+24:9383,
                               m.WATCHES[2][1]:9384, m.WATCHES[3][1]:len(self.cohort.nodes),
                               m.WATCHES[4][1]:(1<<len(self.cohort.nodes))-1})
            h.last[(i,1)] = 9383
            h._traffic[i].update(dict(pfis_requests=9383,
                                      pfis_completions_published=9383,
                                      pfis_frames_submitted=9383))
        return h

    def menu(self, p):
        return dict(row(info=(IDENTITY,1)), watches=p.words(a for _,a in m.WATCHES))

    def plan(self, nodes=None):
        return prepare_post_frame_plan(self.cohort, nodes or self.nodes[:3], menu_provider=self.menu)

    def test_expansion_keeps_old_host_and_retired_ids(self):
        h = self.source()
        a,b,c,d = self.nodes
        plan = self.plan()
        bus = plan.detached_bus()
        self.assertEqual((plan.source_generation,plan.target_generation),(3,4))
        self.assertEqual(bus.generation,4)
        self.assertEqual(bus.guids[:2],h.bus.guids)
        self.assertNotIn(bus.guids[2], h.bus.guids)
        self.assertEqual(plan.retired_request_ids(),{(0,0):11,(0,1):9383,(1,0):11,(1,1):9383})
        for peer in bus.peers:
            self.assertEqual([x.selector for x in peer.callbacks],[RESET,STATUS])
            self.assertFalse(any(peer.queues.values()) or peer.outstanding)
        self.assertIs(self.cohort.host.host,h)
        self.assertFalse(h.bus.closed)
        self.assertEqual(self.cohort.nodes,(a,b))
        self.assertEqual(c.state,'staged')
        self.assertTrue(plan.membership_locked)
        self.assertFalse(any(n.peer.writes for n in self.nodes))
        self.assertTrue(all(n.process.poll() is None for n in self.nodes))

    def test_peer_reorder_and_retirement(self):
        h = self.source()
        a,b,c,d = self.nodes
        h.last[(1,0)] = 12
        b.peer.mem[self.arena.mailbox+4] = b.peer.mem[self.arena.mailbox+24] = 12
        p = self.plan((b,c))
        self.assertEqual(p.peers[0].guid,h.bus.guids[1])
        self.assertEqual(p.retired_guids,(h.bus.guids[0],))
        self.assertEqual(p.retired_request_ids(),{(0,0):12,(0,1):9383})
        self.assertEqual(p.peers[1].old_index,None)
        self.assertEqual(a.state,'bound')

    def test_three_to_two_rehearsal_keeps_survivor_order(self):
        a,b,c,d = self.nodes
        rebind_fresh(self.cohort, (a,b,c))
        h = self.source()
        plan = self.plan((c,a))
        self.assertEqual(plan.detached_bus().guids,(h.bus.guids[2],h.bus.guids[0]))
        self.assertEqual(plan.retired_guids,(h.bus.guids[1],))
        self.assertEqual(plan.retired_request_ids(),{(0,0):11,(0,1):9383,(1,0):11,(1,1):9383})
        self.assertTrue(plan.check_ack(4,self.ack(plan)))
        self.assertEqual(self.cohort.nodes,(a,b,c))
        self.assertEqual(b.state,'bound')
        self.assertFalse(h.bus.closed)
        self.assertTrue(plan.membership_locked)

    def ack(self, plan):
        bus = plan.detached_bus()
        count = len(plan.peers)
        return tuple(AckSample(NodeObservation((0,1,p.native_sequence,count,(1<<count)-1),
                          (0,)*7,p.pfis_header,(0,)*4,
                          (MAGIC,1,p.heartbeat+1,0,1,p.worker_thread or 33,0)),
                          bus.topology(i)[:72],p.status_count+1,p.pfis_requests)
                     for i,p in enumerate(plan.peers))

    def test_ack_requires_fresh_callback_worker_and_exact_new_topology(self):
        self.source()
        p = self.plan()
        rows = self.ack(p)
        self.assertTrue(p.check_ack(4,rows))
        self.assertTrue(p.membership_locked)
        for stale in (replace(rows[0],status_count=p.peers[0].status_count),
                      replace(rows[0],status=bytes(72)),
                      replace(rows[0],native=replace(rows[0].native,event=(1,0,0,0))),
                      replace(rows[0],native=replace(rows[0].native,watches=(0,1,9384,2,3)))):
            self.assertFalse(p.check_ack(4,(stale,*rows[1:])))
        with self.assertRaisesRegex(m.InstallRejected,'generation'):
            p.check_ack(5,rows)

    def test_detached_host_publishes_new_status_without_replaying_retired_headers(self):
        self.source()
        plan = self.plan()
        peers = tuple(Fake() for _ in plan.peers)
        host = MailboxHost(peers,bus=plan.detached_bus())
        host.last.update(plan.retired_request_ids())
        for i,(fake,p) in enumerate(zip(peers,plan.peers)):
            if p.old_index is not None:
                rid = p.request_ids[0]
                fake.put(fake.layout.slots[0],struct.pack('<7I',1,rid,0,8,0,0,rid))
                fake.put(fake.layout.slots[1],struct.pack('<7I',*p.pfis_header))
            host._callback_traffic[i][STATUS] = p.status_count
        host.step()
        for fake in peers:
            self.assertEqual(fake.read(fake.layout.event+4),RESET)
            fake.put(fake.layout.event,bytes(4))  # simulated native consumption
        host.step()
        rows = list(self.ack(plan))
        for i,(fake,p) in enumerate(zip(peers,plan.peers)):
            self.assertEqual(fake.read(fake.layout.event+4),STATUS)
            status = fake.block(fake.layout.event+16,72)
            fake.put(fake.layout.event,bytes(4))
            rows[i] = replace(rows[i],status=status,status_count=host._callback_traffic[i][STATUS])
        self.assertTrue(plan.check_ack(host.bus.generation,rows))
        self.assertEqual(host.submitted,0)
        self.assertEqual(host.completed,0)
        self.assertEqual(host.last,plan.retired_request_ids())
        self.assertTrue(all(not any(p.queues.values()) for p in host.bus.peers))
        self.assertTrue(plan.membership_locked)

    def test_fresh_pfis_even_with_new_id_rejected_during_ack(self):
        self.source()
        p = self.plan()
        rows = self.ack(p)
        for bad in (replace(rows[0],pfis_requests=9384),
                    replace(rows[0],native=replace(rows[0].native,pfis=(1,9384,0x80000001,124,992,0,0))),
                    replace(rows[0],native=replace(rows[0].native,watches=(0,1,9385,3,7)))):
            with self.assertRaisesRegex(m.InstallRejected,'PFIS activity'):
                p.check_ack(4,(bad,*rows[1:]))
        with self.assertRaisesRegex(m.InstallRejected,'worker'):
            p.check_ack(4,(replace(rows[0],native=replace(rows[0].native,proof=(MAGIC,1,100,0,1,99,0))),*rows[1:]))

    def test_retired_id_replay_is_rejected_by_actual_mailbox_host(self):
        self.source()
        plan = self.plan()
        for lane,rid,sel,data in ((0,11,0,b'12345678'),(1,9383,selector(1,9383),b'x'*124)):
            peers = tuple(Fake() for _ in plan.peers)
            host = MailboxHost(peers,bus=plan.detached_bus())
            host.last.update(plan.retired_request_ids())
            peers[0].request(lane,rid,sel,data)
            with self.assertRaisesRegex(RuntimeError,'stale request id'):
                host.step()
            self.assertTrue(host.faulted and host.bus.closed)
            self.assertFalse(any(p.writes for p in peers))

    def test_fresh_id_frame_never_published_even_in_batch_with_control(self):
        self.source()
        plan = self.plan()
        peers = tuple(Fake() for _ in plan.peers)
        host = MailboxHost(peers,bus=plan.detached_bus())
        host.last.update(plan.retired_request_ids())
        peers[0].request(0,12,0,b'12345678')
        peers[1].request(1,9384,selector(1,1),b'x'*124)
        with self.assertRaisesRegex(RuntimeError,'control epoch rejects PFIS'):
            host.step()
        self.assertTrue(host.faulted and host.bus.closed)
        self.assertFalse(any(p.writes for p in peers))
        self.assertTrue(all(not any(p.queues.values()) for p in host.bus.peers))

    def test_live_control_swap_preserves_history_and_ack_keeps_frames_locked(self):
        old = self.source()
        a,b,c,d = self.nodes
        h = self.cohort.host
        transition = rebind_post_frame_control(self.cohort,(b,a,c),operator_confirmed=True,
                                               menu_provider=self.menu)
        self.assertIs(self.cohort.host,h)
        self.assertTrue(old.bus.closed)
        self.assertEqual(h.host.last,transition.plan.retired_request_ids())
        self.assertEqual(h.host.last_pfis_generation,[0,0,None])
        self.assertEqual(h.host.last_native_reset_generation,3)
        self.assertEqual(transition.plan.peers[0].pfim_publication,'published-state-retained')
        self.assertFalse(transition.check(self.cohort))
        for i,n in enumerate(self.cohort.nodes):
            p = transition.plan.peers[i]
            self.status(n,h.host.bus.topology(i)[:72])
            mb = self.arena.mailbox
            n.peer.mem.update({mb+0xb00:MAGIC,mb+0xb04:1,mb+0xb08:p.heartbeat+1,
                               mb+0xb10:1,mb+0xb14:p.worker_thread or 33,
                               m.WATCHES[3][1]:3,m.WATCHES[4][1]:7})
            h.host._callback_traffic[i][STATUS]=p.status_count+1
        self.assertTrue(transition.check(self.cohort))
        self.assertEqual(len(transition.ack_samples), 3)
        self.assertTrue(transition.plan.check_ack(4, transition.ack_samples))
        self.assertTrue(transition.membership_locked)
        # Even after exact acknowledgement, a new frame header is a terminal
        # fault rather than permission to reuse the old frame epoch.
        a.peer.mem[self.arena.mailbox+0x500]=1
        import io
        from contextlib import redirect_stderr
        trace=io.StringIO()
        with redirect_stderr(trace), self.assertRaisesRegex(m.InstallRejected,'PFIS activity'):
            self.cohort.poll()
        self.assertIn('POST_FRAME_FAULT',trace.getvalue())
        self.assertIn('PFIS-header-changed',trace.getvalue())
        self.assertEqual(self.cohort.state,'closed')
        self.assertTrue(all(n.process.poll() is not None for n in (a,b,c)))
        self.assertIsNone(d.process.poll())
        self.assertFalse(any(n.peer.writes for n in self.nodes))

    def test_control_ack_timeout_disposes_all_and_never_allows_retry(self):
        self.source()
        a,b,c,d = self.nodes
        transition = rebind_post_frame_control(self.cohort,(a,b,c),operator_confirmed=True,
                                               menu_provider=self.menu)
        with patch('research.gt3.post_frame_transition.time.monotonic',return_value=transition.deadline+1):
            with self.assertRaisesRegex(m.InstallRejected,'timeout'):
                self.cohort.poll()
        self.assertEqual(self.cohort.state,'closed')
        self.assertFalse(transition.acknowledged)
        self.assertTrue(all(n.process.poll() is not None for n in (a,b,c)))
        self.assertIsNone(d.process.poll())

    def test_control_swap_retires_removed_process_and_records_history(self):
        old = self.source()
        a,b,c,d = self.nodes
        transition = rebind_post_frame_control(self.cohort,(b,c),operator_confirmed=True,
                                               menu_provider=self.menu)
        self.assertEqual(a.state,'disposed')
        self.assertIsNotNone(a.process.poll())
        self.assertEqual(transition.plan.retired_peers[0].request_ids,(11,9383))
        self.assertEqual(self.cohort._post_frame_history,(transition.plan,))
        self.assertTrue(old.bus.closed)
        self.assertEqual(self.cohort.host.host.last,{(0,0):11,(0,1):9383})
        self.assertFalse(any(n.peer.writes for n in self.nodes))

    def test_unexpected_reset_abandons_control_epoch_before_publication(self):
        self.source()
        plan = self.plan()
        peers = tuple(Fake() for _ in plan.peers)
        host = MailboxHost(peers,bus=plan.detached_bus())
        host.last.update(plan.retired_request_ids())
        peers[0].request(0,12,0x40000000,b'')
        with self.assertRaisesRegex(RuntimeError,r'rejects unexpected RESET: peer=0, request=24, selector=0x40000000, generation=4'):
            host.step()
        self.assertTrue(host.faulted and host.bus.closed)
        self.assertFalse(any(p.writes for p in peers))

    def test_source_rejects_no_reset_new_frame_backlog_and_unretired_lane(self):
        h = self.source()
        h.last_native_reset_generation = 2
        with self.assertRaisesRegex(m.InstallRejected,'native reset'):
            self.plan()
        h.last_native_reset_generation = 3
        h.last_pfis_generation[0] = 3
        with self.assertRaisesRegex(m.InstallRejected,'after every peer'):
            self.plan()
        h.last_pfis_generation[0] = 0
        h.bus.peers[0].queues[1].append((9383,bytes(124)))
        with self.assertRaisesRegex(m.InstallRejected,'drained host'):
            self.plan()
        h.bus.peers[0].queues[1].clear()
        self.nodes[0].peer.mem[self.arena.mailbox+0x500+24] = 9382
        with self.assertRaisesRegex(m.InstallRejected,'retired native lane'):
            self.plan()
        self.assertFalse(h.bus.closed)
        self.assertFalse(any(n.peer.writes for n in self.nodes))

    def test_wrong_menu_pause_status_and_changed_connection_refused(self):
        self.source()
        with self.assertRaisesRegex(m.InstallRejected,'Arcade'):
            prepare_post_frame_plan(self.cohort,self.nodes[:3],menu_provider=lambda p:dict(self.menu(p),name='ar/connect'))
        self.nodes[0].peer.status = 0
        with self.assertRaises(m.InstallRejected):
            self.plan()
        self.nodes[0].peer.status = 1
        self.nodes[0].peer.mem[0x004ab1f8] = 0
        with self.assertRaisesRegex(m.InstallRejected,'old topology'):
            self.plan()
        self.nodes[0].peer.epoch += 1
        with self.assertRaisesRegex(m.InstallRejected,'transport lost'):
            self.plan()


if __name__ == '__main__':
    unittest.main()
