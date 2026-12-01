"""Read-only adapter preparation through independent pinned synthetic peers."""
import shutil
import unittest
from unittest.mock import patch

from research.gt3.adapter_preparation import build_late_guest
from research.gt3.direct_attachment import DirectRejected
from research.gt3.direct_preflight import check_endpoint
from research.gt3.native_heap_experiment import OBJECT
from research.gt3.native_boundary import _CONTEXT, _FIELDS, _QUEUE, _SERVER
from research.gt3.observe_stock import SIGNATURES, WATCHES
from research.gt3.full_driver_plan import INTEGRATION
from tests.test_gt3_direct_attachment import Backend, Client
from tests.test_gt3_native_heap_experiment import Fake
import json
from pathlib import Path


class DirectPreflightTests(unittest.TestCase):
    def setUp(self):
        self.backend = Backend()
        self.client = Client('/a', backend=self.backend)
        self.client.status = 1
        self.client.memory.update(Fake().mem)
        plan = json.loads((Path(__file__).resolve().parents[1] /
                           'research/gt3/native-patch-plan.json').read_text())
        for row in plan['changes']:
            self.client.memory[int(row['address'], 16)] = int(row['original'], 16)
        self.client.memory.update(SIGNATURES)
        self.client.memory.update(zip((a for _, a in WATCHES), (0, 1, 0, 0, 0)))
        self.client.words = lambda addrs: tuple(self.client.memory.get(a, 0) for a in addrs)

    def check(self, **kwargs):
        before = dict(self.client.memory)
        try:
            return check_endpoint('/a', backend=self.backend,
                                  factory=lambda *a, **k: self.client, **kwargs)
        finally:
            self.assertTrue(self.client.closed)
            self.assertEqual(before, self.client.memory)

    def test_running_rejected_before_build(self):
        self.client.status = 0
        with self.assertRaisesRegex(DirectRejected, 'paused'):
            self.check(builder=lambda _: self.fail('unexpected build'))

    def test_active_native_state_rejected_before_build(self):
        self.client.memory[WATCHES[2][1]] = 7
        with self.assertRaisesRegex(DirectRejected, 'prelink'):
            self.check(builder=lambda _: self.fail('unexpected build'))

    def test_bad_allocator_rejected_before_build(self):
        self.client.memory[OBJECT] = 0
        with self.assertRaisesRegex(RuntimeError, 'allocator'):
            self.check(builder=lambda _: self.fail('unexpected build'))

    @unittest.skipUnless(shutil.which('clang') and shutil.which('ld.lld'), 'cross tools required')
    def test_real_adapter_build_and_audit_without_guest_writes(self):
        row = self.check()
        self.assertEqual((row.state, row.arena_bytes, row.hook_count),
                         ('prepared-observation', 32768, 14))
        self.assertGreater(row.code_bytes, 0)
        self.assertEqual(len(row.code_sha256), 64)
        self.assertFalse(row.installation_allowed)

    @unittest.skipUnless(shutil.which('clang') and shutil.which('ld.lld'), 'cross tools required')
    def test_original_registration_is_reported_not_authorized(self):
        fields = dict(magic0=0xac1dcafe, magic1=0xdeadbeaf,
                      recv_buffer=0x004aaf40, send_buffer=0x004aaf00,
                      server_id=0x45574650, server_handler=0x0026e5c0,
                      server_buffer=0x004aaf40, server_queue=_QUEUE,
                      queue_registered=_SERVER, control_server=1, frame_server=2)
        self.client.memory.update({_CONTEXT+_FIELDS[k]: v for k, v in fields.items()})
        report = self.check()
        self.assertEqual(report.native_sif_state, 'native-sif-registered-and-bound')
        self.assertTrue(report.original_pfwe_registered)
        self.assertTrue(report.native_clients_bound)
        self.assertFalse(report.installation_allowed)

    @unittest.skipUnless(shutil.which('clang') and shutil.which('ld.lld'), 'cross tools required')
    def test_pause_lost_during_build(self):
        def builder(arena):
            result = build_late_guest(arena)
            self.client.status = 0
            return result
        with self.assertRaisesRegex(DirectRejected, 'status changed'):
            self.check(builder=builder)

    @unittest.skipUnless(shutil.which('clang') and shutil.which('ld.lld'), 'cross tools required')
    def test_unobserved_resume_pause_does_not_authorize_installation(self):
        # The real stock emulator reproduced this gap in sampled PINE status.
        def builder(arena):
            result = build_late_guest(arena)
            self.client.status = 0
            self.client.status = 1
            return result
        row = self.check(builder=builder)
        self.assertTrue(row.heap_revalidated)
        self.assertFalse(row.continuous_pause_proven)
        self.assertFalse(row.cache_coherency_proven)
        self.assertFalse(row.installation_allowed)

    @unittest.skipUnless(shutil.which('clang') and shutil.which('ld.lld'), 'cross tools required')
    def test_candidate_revalidation_rejects_changed_observation(self):
        from research.gt3.native_heap_general import prepare_general
        from dataclasses import replace
        def changed(peer):
            result = prepare_general(peer)
            return replace(result, scanned=result.scanned + 1)
        with patch('research.gt3.direct_preflight.prepare_general', side_effect=changed):
            with self.assertRaisesRegex(DirectRejected, 'heap changed'):
                self.check()


if __name__ == '__main__':
    unittest.main()
