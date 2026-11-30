"""Synthetic qualification harness; no native Windows or game execution."""
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import Mock, patch

from arcade_profiles import EX, JP
from hub.cobra_qualification import ReadOnlyOwnedPine, relay_check
from hub.manager import HubManager
from platforms.transport import Target
from platforms.windows_cohort import CobraQualificationBackend
from tests.test_hub_cobra_admission import Client
from tests import test_win08_cobra_jobs as job_fixture


class SyntheticBackend:
    full_process_evidence = True
    observation_only = False
    requires_owned_evidence = True
    cobra_qualification_only = True

    def __init__(self, cohort):
        self.cohort = cohort

    def resolve_endpoint(self, endpoint):
        port = int(endpoint)
        return Target(endpoint, ('tcp', port)) if self.cohort.instance_status()[port][0] == 'running' else None

    def owns_process(self, identity):
        return self.cohort.owns_process(identity)

    def process_identity(self, pid):
        for port in (28011, 28012):
            if self.cohort.instance_status()[port][0] == 'running':
                process = self.cohort.cabinet_process(port)
                if process.pid == pid:
                    return process.identity
        return None


class SyntheticClient(Client):
    def __init__(self, endpoint, process, profile, role, backend):
        super().__init__(endpoint, process, profile, role)
        self._backend = backend

    def info(self):
        if not self.connected and self.pinned is None:
            try:
                self.process = self._backend.cohort.cabinet_process(int(self.endpoint))
            except RuntimeError:
                return None
            self.epoch += 1
        return super().info()

    def connection_process_snapshot(self):
        if not self.connected:
            return None
        return self.epoch, self.process.identity, self._backend.owns_process(self.process.identity)


class QualificationTests(unittest.TestCase):
    def setUp(self):
        fixture = job_fixture.CobraJobTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.cohort = fixture.cohort
        self.jobs = fixture.jobs
        self.locks = fixture.locks
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        from dataclasses import replace
        self.cohort.plans = tuple(replace(p, profile=self.root/p.profile,
                                         data_root=self.root/p.profile/'PCSX2x6') for p in self.cohort.plans)
        self.cohort._preflight.return_value = self.cohort.plans
        self.cohort.wait_ready = Mock()
        self.backend = SyntheticBackend(self.cohort)
        self.hubs = []
        self.clients = []
        self.profiles = (EX, EX)
        self.started = []
        self.relayed = []

    def hub_factory(self, endpoints, **options):
        def client_factory(name):
            index = int(name)-28011
            process = self.cohort.cabinet_process(int(name))
            client = SyntheticClient(name, process, self.profiles[index], 1-index, self.backend)
            self.clients.append(client)
            return client
        hub = HubManager(endpoints, client_factory=client_factory, probe=SyntheticClient.info, **options)
        self.hubs.append(hub)
        return hub

    def startup(self, clients, profile):
        result = Mock()
        result.map.profile = profile
        def initialize(timeout, health, before_write):
            health()
            self.started.append((profile.id, result.order))
            result.clients = tuple(clients[i] for i in result.order)
            before_write()
            return {'revision': profile.id, 'cabinet_endpoints': [p.endpoint for p in result.clients]}
        result.initialize.side_effect = initialize
        return result

    def relay(self, clients, *args, **kwargs):
        self.relayed.append(tuple(p.endpoint for p in clients))
        for p in clients:
            p.check()
            self.assertTrue(p.armed)

    def run_check(self, **options):
        return relay_check(self.cohort, threading.Event(), evidence=self.root/'evidence',
                           confirmed=True, startup_timeout=2, seconds=1, notify=Mock(),
                           hub_factory=self.hub_factory, backend_factory=lambda *a, **k: self.backend,
                           startup=self.startup, relay=self.relay, **options)

    def test_ex_repeated_sessions_share_hub_and_new_job_generations(self):
        reports = self.run_check(sessions=2)
        self.assertEqual(len(self.hubs), 1)
        self.assertEqual(self.started, [('cobra.ex', (1, 0))]*2)
        self.assertEqual(self.relayed, [('28012', '28011')]*2)
        self.assertNotEqual(reports[0]['processes'], reports[1]['processes'])
        self.assertTrue(self.hubs[0].closed)
        self.assertTrue(all(job.close.call_count == 1 for job in self.jobs))
        self.assertTrue(all(lock.close.call_count == 0 for lock in self.locks))

    def test_jp_uses_same_worker_and_native_role_order(self):
        self.profiles = (JP, JP)
        self.run_check()
        self.assertEqual(self.started, [('cobra.jp', (1, 0))])
        self.assertEqual(self.relayed, [('28012', '28011')])

    def test_mixed_revision_never_starts_worker(self):
        self.profiles = (EX, JP)
        with self.assertRaisesRegex(RuntimeError, 'mixed Cobra'):
            self.run_check()
        self.assertEqual(self.started, [])
        self.assertEqual(self.relayed, [])

    def test_explicit_confirmation_and_normal_backend_unchanged(self):
        with self.assertRaises(ValueError):
            CobraQualificationBackend(self.cohort)
        candidate = CobraQualificationBackend(self.cohort, confirmed=True)
        self.assertTrue(candidate.cobra_qualification_only)
        from platforms.windows_cohort import CohortWindowsBackend
        self.assertTrue(CohortWindowsBackend(self.cohort).observation_only)
        self.assertTrue(candidate.requires_owned_evidence)

    def test_generic_admission_rejected_on_candidate(self):
        hub = self.hub_factory(('28011', '28012'), backend=self.backend)
        self.addCleanup(hub.close)
        hub.tick()
        with self.assertRaisesRegex(RuntimeError, 'refuses generic'):
            hub.start_session(('28011', '28012'), Mock())

    def test_read_only_command_filter(self):
        process = self.cohort.cabinet_process(28011)
        client = ReadOnlyOwnedPine(process, self.backend)
        client.check = Mock()
        with patch('pine_sol.Pine.call', return_value=b'') as call:
            with self.assertRaisesRegex(RuntimeError, 'non-read'):
                client.call(bytes((6,))+bytes(8))
            call.assert_not_called()
            client.call(bytes((2,))+bytes(4))
            call.assert_called_once()


if __name__ == '__main__':
    unittest.main()
