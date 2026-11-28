import unittest
from pathlib import Path
from unittest.mock import Mock

from hub.gt3_admission import Gt3Admission
from hub.manager import HubManager
from tests.hub_synthetic_backend import SyntheticHubBackend
from hub.node import ProcessIdentity
from protocol_registry import scan
from research.gt3.hook_transaction import IDENTITY
from tests.test_gt3_disposable_supervisor import FakeProcess

ROOT = Path(__file__).resolve().parents[1]


class Client:
    def __init__(self, endpoint):
        self.endpoint = endpoint
        self.pid = int(endpoint)
        self.epoch = 1
        self.metadata = (IDENTITY, 0)
        self.pinned = None

    def info(self):
        return self.metadata

    def connection_snapshot(self):
        return (self.epoch, self.pid) if self.metadata is not None else None

    def pin_connection(self, epoch):
        assert self.epoch == epoch and self.pinned is None
        self.pinned = epoch

    def unpin_connection(self, epoch):
        assert self.pinned == epoch
        self.pinned = None

    def close(self):
        pass


class AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.clients, self.processes, self.identities = {}, {}, {}
        self.names = tuple(str(i) for i in range(28011, 28019))
        for name in self.names:
            p = FakeProcess(); p.pid = int(name)
            self.processes[name] = p
            self.identities[p.pid] = ProcessIdentity(p.pid, 1, 'boot')
        def factory(name):
            self.clients[name] = Client(name)
            return self.clients[name]
        self.hub = HubManager(self.names, client_factory=factory, backend=SyntheticHubBackend(),
                              registry_provider=lambda: scan(ROOT / 'protocols'),
                              identity_provider=self.identities.get)
        self.addCleanup(self.hub.close)
        self.factory = Mock(side_effect=self.installation)
        self.admission = Gt3Admission(self.hub, factory=self.factory,
                                     identity_provider=self.identities.get)
        self.hub.tick()

    def installation(self, clients, processes, **kwargs):
        self.assertEqual(kwargs, {'explicitly_disposable': True})
        self.assertTrue(all(c.pinned == c.epoch for c in clients))
        inst = Mock()
        inst.state = 'new'
        def install():
            inst.state = 'resident'
            return {'native_workers_ready': [False] * len(clients)}
        def dispose():
            for p in processes:
                p.terminate()
            inst.state = 'closed'
        inst.install.side_effect = install
        inst.poll.return_value = {'native_workers_ready': [True] * len(clients)}
        inst.dispose.side_effect = dispose
        return inst

    def authorize(self, names):
        for name in names:
            self.admission.authorize(name, self.processes[name], explicitly_disposable=True)

    def pause(self, names):
        for name in names:
            self.clients[name].metadata = (IDENTITY, 1)
        self.hub.tick()

    def test_detection_does_not_authorize_or_install(self):
        self.pause(self.names)
        with self.assertRaises(ValueError):
            self.admission.arm(self.names[:2])
        with self.assertRaises(ValueError):
            self.admission.authorize(self.names[0], self.processes[self.names[0]])
        self.admission.advance()
        self.factory.assert_not_called()

    def test_cohort_waits_for_pause_and_excludes_newcomers(self):
        a,b,c = self.names[:3]
        self.authorize((a,b)); self.admission.arm((a,b))
        self.pause((a,)); self.assertIsNone(self.admission.advance())
        self.pause((b,)); sid = self.admission.advance(); self.assertIsNotNone(sid)
        self.factory.assert_not_called()
        self.hub.tick(); self.factory.assert_called_once()
        self.authorize((c,)); self.pause((c,))
        self.assertEqual(self.admission.advance(), sid)
        states = {s.endpoint:s.state for s in self.admission.snapshot()}
        self.assertEqual([states[n] for n in (a,b,c)], ['worker-ready','worker-ready','ready-for-preflight'])
        self.assertFalse(self.hub.snapshot()[2].session)
        with self.assertRaises(ValueError): self.admission.arm((a,b,c))
        self.admission.cancel()
        self.assertTrue(all(self.processes[n].poll() is not None for n in (a,b)))
        self.assertIsNone(self.processes[c].poll())
        self.assertFalse(self.hub.closed)

    def test_all_counts(self):
        self.authorize(self.names); self.pause(self.names)
        for count in range(2,9):
            with self.subTest(count=count):
                self.admission.arm(self.names[:count])
                self.assertIsNotNone(self.admission.advance())
                # Cancel before any installation; no owned VM should be killed.
                self.admission.cancel()
                self.hub.tick()
        self.factory.assert_not_called()
        self.assertTrue(all(p.poll() is None for p in self.processes.values()))

    def test_mismatched_kernel_process_cannot_be_admitted(self):
        a,b = self.names[:2]
        self.authorize((a,b)); self.admission.arm((a,b))
        self.clients[b].pid = 999
        self.pause((a,b)); self.assertIsNone(self.admission.advance())
        self.assertEqual(self.admission.snapshot()[1].state, 'ownership-unverified')
        self.factory.assert_not_called()

    def test_pause_lost_after_lease_prevents_install(self):
        a,b = self.names[:2]
        self.authorize((a,b)); self.admission.arm((a,b)); self.pause((a,b))
        self.admission.advance(); self.clients[b].metadata = (IDENTITY,0)
        self.hub.tick(); self.admission.advance()
        self.factory.assert_not_called()
        self.assertIsNone(self.admission.session)
        self.assertEqual(self.admission.snapshot()[0].state,'faulted')
        self.assertFalse(self.hub.closed)

    def test_reset_invalidates_armed_cohort_and_disposes_active(self):
        a,b = self.names[:2]
        self.authorize((a,b)); self.admission.arm((a,b))
        self.hub.request_protocol_reset(); self.hub.tick(); self.admission.advance()
        self.assertIsNone(self.admission.armed)
        self.hub.request_protocol_reset(); self.hub.tick()
        self.admission.arm((a,b)); self.pause((a,b)); self.admission.advance(); self.hub.tick()
        self.hub.request_protocol_reset(); self.hub.tick(); self.admission.advance()
        self.assertIsNone(self.admission.session)
        self.assertTrue(all(self.processes[n].poll() is not None for n in (a,b)))
        self.assertFalse(self.hub.closed)

    def test_failed_disposal_quarantines_and_blocks_switch(self):
        a,b = self.names[:2]
        self.authorize((a,b)); self.admission.arm((a,b)); self.pause((a,b))
        self.admission.advance(); self.hub.tick()
        self.admission.driver.installation.dispose.side_effect = RuntimeError('unconfirmed disposal')
        self.hub.request_protocol_reset(); self.hub.tick(); self.admission.advance()
        self.assertTrue(self.hub.protocol_snapshot().blocked)
        self.assertTrue(all(s.quarantined for s in self.hub.snapshot()[:2]))
        self.assertFalse(self.hub.closed)
