import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, patch

from hub.gt3_staging import Gt3Staging
from hub.gt3_cli import Launcher
from hub.manager import HubManager
from tests.hub_synthetic_backend import SyntheticHubBackend
from hub.node import ProcessIdentity
from protocol_registry import scan
from tests.test_hub_gt3_admission import Client
from tests.test_gt3_disposable_supervisor import FakeProcess
from research.gt3.hook_transaction import IDENTITY

ROOT = Path(__file__).resolve().parents[1]


class StagingTests(unittest.TestCase):
    def setUp(self):
        self.names = ('28011','28012','28013')
        self.clients = {n:Client(n) for n in self.names}
        self.procs = {n:FakeProcess() for n in self.names}
        for n, p in self.procs.items(): p.pid = int(n)
        self.identities = {p.pid:ProcessIdentity(p.pid,1,'boot') for p in self.procs.values()}
        self.hub = HubManager(self.names, client_factory=self.clients.get, backend=SyntheticHubBackend(),
                              identity_provider=self.identities.get,
                              registry_provider=lambda:scan(ROOT/'protocols'))
        self.addCleanup(self.hub.close)
        self.nodes = {}
        def node_factory(peer, process, **kwargs):
            self.assertEqual(peer.pinned, peer.epoch)
            node = Mock(peer=peer, process=process, identity=self.identities[process.pid], state='new')
            node.prepare.return_value = node
            def stage(): node.state='staged'; return node
            def verify():
                if peer.metadata != (IDENTITY,1): raise RuntimeError('not paused')
                return True
            def dispose(): process.terminate(); node.state='disposed'
            node.stage.side_effect=stage; node.verify_staged.side_effect=verify; node.dispose.side_effect=dispose
            self.nodes[peer.endpoint]=node
            return node
        def cohort_factory(nodes):
            cohort=Mock(state='new')
            status = {'stage': 'active', 'traffic': {'topology_generation': 1,
                       'peers': [{} for _ in nodes]}, 'native_workers_ready': [False]*len(nodes)}
            def attach():
                for n in nodes: n.verify_staged()
                for n in nodes: n.state='bound'
                cohort.state='resident'; return status
            cohort.poll.return_value = status
            def dispose():
                for n in nodes: n.process.terminate(); n.state='disposed'
                cohort.state='closed'
            cohort.attach.side_effect=attach; cohort.dispose.side_effect=dispose
            return cohort
        self.staging=Gt3Staging(self.hub,node_factory=node_factory,cohort_factory=cohort_factory,
                                identity_provider=self.identities.get)
        for n,c in self.clients.items():
            c.metadata=(IDENTITY,1)
            self.staging.authorize(n,self.procs[n],explicitly_disposable=True)
        self.hub.tick()

    def stage(self,*names):
        ids=[self.staging.stage(n) for n in names]; self.hub.tick(); return ids

    def test_transfer_preserves_pin_and_does_not_dispose(self):
        a,b,c=self.names
        self.stage(a,b); tokens=[s.token for s in self.hub.snapshot()[:2]]
        old=[self.staging.stages[n][1] for n in (a,b)]
        sid=self.staging.connect((a,b))
        self.assertTrue(all(self.hub.lease_current(sid,t) for t in tokens))
        self.assertEqual([d.state for d in old],['transferred']*2)
        self.assertTrue(all(self.clients[n].pinned==1 for n in (a,b)))
        self.hub.tick();self.assertEqual(self.staging.active[1].state,'resident')
        self.stage(c);self.assertEqual(self.staging.stages[c][1].state,'staged')
        with self.assertRaisesRegex(ValueError,'cannot be resized'): self.staging.connect((a,b,c))
        self.staging.stop(c);self.assertIsNotNone(self.procs[c].poll())
        self.assertTrue(all(self.procs[n].poll() is None for n in (a,b)))
        self.staging.stop();self.assertTrue(all(p.poll() is not None for p in self.procs.values()))
        self.assertFalse(self.hub.closed)

    def test_resume_handoff_waits_for_attach_not_worker_startup(self):
        a,b,_ = self.names
        self.assertEqual(self.staging.resume_status().state, 'no-cohort')
        self.stage(a,b)
        self.assertFalse(self.staging.resume_status().ready)
        sid = self.staging.connect((a,b))
        pending = self.staging.resume_status()
        self.assertEqual((pending.state,pending.session,pending.endpoints),
                         ('initializing',sid,(a,b)))
        self.assertFalse(pending.ready)
        self.hub.tick()
        ready = self.staging.resume_status()
        self.assertEqual(ready.state,'ready-to-resume')
        self.assertTrue(ready.ready)
        self.assertEqual(self.staging.active[1].status['native_workers_ready'],[False,False])
        self.clients[a].metadata = (IDENTITY,0)
        self.assertEqual(self.staging.resume_status().state,'resume-started')
        # Cached hub discovery metadata is still paused for leased endpoints.
        self.assertEqual(self.hub.snapshot()[0].info,(IDENTITY,1))
        self.clients[a].metadata = (IDENTITY,1)
        self.hub.tick()
        self.assertEqual(self.staging.resume_status().state,'resume-started')
        for n in (a,b): self.clients[n].metadata = (IDENTITY,0)
        self.hub.tick()
        self.assertEqual(self.staging.resume_status().state,'resumed')
        for n in (a,b): self.clients[n].metadata = (IDENTITY,1)
        self.hub.tick()
        self.assertFalse(self.staging.resume_status().ready)
        self.staging.end_cohort()
        self.assertEqual(self.staging.resume_status().state,'no-cohort')

    def test_early_resume_fault_never_reports_ready(self):
        a,b,_ = self.names
        self.stage(a,b); self.staging.connect((a,b))
        self.clients[b].metadata = (IDENTITY,0)
        self.assertFalse(self.staging.resume_status().ready)
        self.hub.tick()
        self.assertEqual(self.staging.resume_status().state,'no-cohort')
        self.assertTrue(all(self.procs[n].poll() is not None for n in (a,b)))
        self.assertTrue(any(e.kind=='session_faulted' for e in self.hub.drain_events()))

    def test_resume_revoked_on_lease_change(self):
        a,b,_ = self.names
        self.stage(a,b); self.staging.connect((a,b)); self.hub.tick()
        self.assertTrue(self.staging.resume_status().ready)
        self.clients[b].epoch += 1
        self.assertEqual(self.staging.resume_status().state,'unavailable')
        self.clients[b].epoch -= 1
        self.assertFalse(self.staging.resume_status().ready)

    def test_resume_revoked_on_reset(self):
        a,b,_ = self.names
        self.stage(a,b); self.staging.connect((a,b)); self.hub.tick()
        self.assertTrue(self.staging.resume_status().ready)
        self.hub.request_protocol_reset()
        self.assertEqual(self.staging.resume_status().state,'unavailable')
        self.hub.tick()
        self.assertEqual(self.staging.resume_status().state,'no-cohort')

    def test_resume_revoked_on_topology_change(self):
        a,b,_ = self.names
        self.stage(a,b); self.staging.connect((a,b)); self.hub.tick()
        self.assertTrue(self.staging.resume_status().ready)
        self.staging.active[1].status['traffic']['topology_generation'] += 1
        self.assertEqual(self.staging.resume_status().state,'unavailable')

    def test_resume_invalid_status_never_arms(self):
        a,b,_ = self.names
        self.stage(a,b); self.staging.connect((a,b)); self.hub.tick()
        self.assertTrue(self.staging.resume_status().ready)
        with patch.object(self.clients[b], 'info', side_effect=OSError('lost')):
            self.assertEqual(self.staging.resume_status().state,'unavailable')
        self.assertFalse(self.staging.resume_status().ready)

    def test_launcher_resume_status_published_only_on_transition(self):
        a,b,_ = self.names
        self.stage(a,b)
        launcher = Launcher(self.hub,self.staging,'exe','iso',(),())
        out = StringIO()
        with redirect_stdout(out):
            launcher.command('connect 1 2')
            launcher.service_resume_status()
            self.hub.tick()
            launcher.service_resume_status()
            launcher.service_resume_status()
            launcher.command('resume-status')
            self.clients[a].metadata = (IDENTITY,0)
            launcher.service_resume_status()
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines),4)
        self.assertIn('RESUME INITIALIZING', lines[0])
        self.assertIn('RESUME READY TO RESUME', lines[1])
        self.assertEqual(lines[1],lines[2])
        self.assertIn('RESUME RESUME STARTED', lines[3])

    def test_next_cohort_keeps_independent_stage_and_reuses_slot(self):
        a,b,c=self.names
        self.stage(a,b); first=self.staging.connect((a,b));self.hub.tick()
        self.stage(c); old=self.hub.snapshot()[2].token
        self.staging.end_cohort()
        self.assertTrue(all(self.procs[n].poll() is not None for n in (a,b)))
        self.assertIsNone(self.procs[c].poll())
        self.assertIn(c,self.staging.stages)
        replacement=FakeProcess(); replacement.pid=int(a)
        self.procs[a]=replacement;self.identities[replacement.pid]=ProcessIdentity(replacement.pid,2,'boot')
        self.clients[a].epoch+=1
        self.staging.authorize(a,replacement,explicitly_disposable=True)
        self.hub.tick(); self.stage(a)
        second=self.staging.connect((c,a)); self.hub.tick()
        self.assertGreater(second,first)
        self.assertTrue(self.hub.lease_current(second,old))
        self.assertFalse(self.hub.closed)

    def test_stale_transfer_leaves_sources_owned(self):
        a,b,_=self.names;ids=self.stage(a,b)
        self.clients[b].epoch+=1
        with self.assertRaisesRegex(RuntimeError,'generation lost'): self.staging.connect((a,b))
        self.assertEqual([s.session for s in self.hub.snapshot()[:2]],ids)
        self.assertIsNone(self.staging.active)
        # Restore simulated epoch only for test cleanup.
        self.clients[b].epoch-=1

    def test_reset_cleans_stages_and_blocks_pending_transfer(self):
        a,b,_=self.names;self.stage(a,b);self.hub.request_protocol_reset()
        with self.assertRaisesRegex(RuntimeError,'reset'): self.staging.connect((a,b))
        self.hub.tick();self.staging.reap();self.assertFalse(self.staging.stages)
        self.assertTrue(all(self.procs[n].poll() is not None for n in (a,b)))

    def test_lost_pause_disposes_only_staged_node(self):
        a,b,_=self.names;self.stage(a,b);self.clients[b].metadata=(IDENTITY,0)
        self.hub.tick();self.staging.reap()
        self.assertIn(a,self.staging.stages);self.assertNotIn(b,self.staging.stages)
        self.assertIsNotNone(self.procs[b].poll());self.assertIsNone(self.procs[a].poll())

    def test_cleanup_failure_blocks_arbitration(self):
        a,b,_=self.names;self.stage(a,b)
        self.nodes[b].dispose.side_effect=RuntimeError('uncertain')
        self.staging.stop(b);self.hub.tick()
        self.assertTrue(self.hub.protocol_snapshot().blocked)
        self.assertTrue(self.hub.snapshot()[1].quarantined)
        with self.assertRaises(ValueError):self.staging.connect((a,b))

    def test_menu_observation_current_cohort_only(self):
        from tests.test_gt3_menu import row
        from tests.test_gt3_phase import sample
        a, b, _ = self.names
        self.stage(a, b)
        sid = self.staging.connect((a, b))
        with self.assertRaises(ValueError):
            self.staging.observe_menu(sid, [row(), row()])
        self.hub.tick()
        driver = self.staging.active[1]
        driver.status = sample(frames=5, control=1, ready=True, linked=True, seq=5)[0]
        observed = self.staging.observe_menu(sid, [row(seq=5), row(seq=5)])
        self.assertTrue(observed.menu.all_arcade and observed.transport.frame_history)
        self.assertTrue(observed.membership_locked)
        with self.assertRaises(ValueError):
            self.staging.observe_menu(sid + 1, [row(), row()])
        self.staging.end_cohort()
        with self.assertRaises(ValueError):
            self.staging.observe_menu(sid, [row(), row()])

    def test_continuous_menu_monitor_lifecycle(self):
        from tests.test_gt3_menu import row
        from tests.test_gt3_phase import sample
        now = [0.]
        self.staging.menu_provider = Mock(return_value=row())
        self.staging.menu_clock = lambda: now[0]
        a, b, _ = self.names
        self.stage(a, b)
        sid = self.staging.connect((a, b))
        self.assertIsNone(self.staging.menu_snapshot(sid).observation)
        self.hub.tick()
        driver = self.staging.active[1]
        driver.cohort.poll.return_value = sample(control=1, ready=True, linked=True)[0]
        self.hub.tick()
        observed = self.staging.menu_snapshot(sid)
        self.assertTrue(observed.observation.menu.all_arcade and observed.membership_locked)
        self.assertIsNone(self.staging.menu_snapshot(sid+1).observation)
        now[0] += 2
        self.assertIsNone(self.staging.menu_snapshot(sid).observation)
        self.staging.menu_provider.return_value = row('ar/connect')
        self.hub.tick()
        self.assertEqual(self.staging.menu_snapshot(sid).observation.menu.phase, 'role-settings')
        self.staging.end_cohort()
        self.assertIsNone(self.staging.menu_snapshot(sid).observation)

    def test_autostage_owner_pause_and_one_shot(self):
        from tests.test_gt3_menu import row
        a, b, _ = self.names
        now = [0.]
        self.staging.menu_clock = lambda: now[0]
        self.staging.autostaging.clock = self.staging.menu_clock
        self.staging.menu_provider = Mock(return_value=row(
            info=(IDENTITY, 1), watches=(0, 1, 0, 0, 0)))
        self.clients[a].metadata = (IDENTITY, 0)
        self.hub.tick()
        with self.assertRaises(ValueError):
            self.staging.autostaging.arm(a)
        self.staging.autostaging.arm(a, operator_confirmed=True)
        self.staging.autostaging.service()
        self.assertNotIn(a, self.staging.stages)
        self.clients[a].metadata = (IDENTITY, 1)
        self.hub.tick()
        self.staging.autostaging.service()
        self.assertIn(a, self.staging.stages)
        self.assertNotIn(a, self.nodes)
        self.hub.tick()
        self.assertNotIn(a, self.nodes)
        self.hub.tick()
        self.assertNotIn(a, self.nodes)
        now[0] += .2
        self.hub.tick()
        self.staging.autostaging.service()
        self.assertEqual(self.staging.autostaging.status[a], 'staged')
        self.assertNotIn(b, self.nodes)
        self.assertIsNone(self.staging.active)
        self.assertNotIn(a, self.staging.autostaging.pending)

    def test_autostage_wrong_page_times_out_without_write(self):
        from tests.test_gt3_menu import row
        a, _, _ = self.names
        now = [0.]
        self.staging.menu_clock = lambda: now[0]
        self.staging.autostaging.clock = self.staging.menu_clock
        self.staging.menu_provider = Mock(return_value=row('ar/connect',
            info=(IDENTITY, 1), watches=(0, 1, 0, 0, 0)))
        self.staging.autostaging.arm(a, operator_confirmed=True)
        self.staging.autostaging.service()
        self.hub.tick()
        now[0] += 31.
        self.hub.tick()
        self.staging.autostaging.service()
        self.assertNotIn(a, self.nodes)
        self.assertNotIn(a, self.staging.stages)
        self.assertNotIn(a, self.staging.autostaging.pending)
        self.assertIsNone(self.procs[a].poll())
        self.assertEqual(self.staging.autostaging.status[a],
                         'reservation ended before staging')

    def test_launcher_command_routing(self):
        launcher=Launcher(self.hub,self.staging,'exe','iso',(),())
        with patch.object(launcher,'launch') as launch:
            self.assertTrue(launcher.command('launch 1'));launch.assert_called_once_with(0)
        with patch.object(self.staging,'stage') as stage:
            launcher.command('stage 2');stage.assert_called_once_with(self.names[1])
        with self.assertRaises(ValueError):launcher.command('connect 1 1')
        with patch.object(self.staging, 'check_membership', return_value=Mock(eligible=False, reason='not ready')) as check:
            launcher.command('check 1 2 3')
            check.assert_called_once_with(self.names, operator_confirmed=True)
        with self.assertRaisesRegex(ValueError, 'CONFIRM'):
            launcher.command('resize 1 2 3')
        with patch.object(self.staging, 'resize', return_value=Mock()) as resize:
            launcher.command('resize 1 2 3 CONFIRM')
            resize.assert_called_once_with(self.names, operator_confirmed=True)
        with self.assertRaisesRegex(ValueError, 'CONFIRM'):
            launcher.command('queue 1 2 3')
        with patch.object(self.staging, 'queue_resize', return_value=Mock(state='queued')) as queued:
            launcher.command('queue 1 2 3 CONFIRM')
            queued.assert_called_once_with(self.names, operator_confirmed=True)
        with patch.object(self.staging, 'cancel_queue', return_value=Mock(state='cancelled')) as cancelled:
            launcher.command('queue cancel')
            cancelled.assert_called_once_with()
        self.assertTrue(launcher.command('queue status'))
        self.assertFalse(launcher.command('quit'))
