"""Read-only callback-registration evidence, with real offline adapter build."""
import json
import shutil
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from research.gt3.adapter_preparation import Prepared, build_late_guest, InstallRejected
from research.gt3.build_guest import Arena, load_segment
from research.gt3.full_driver_plan import integration_plan
from research.gt3.hook_transaction import IDENTITY
from research.gt3.native_boundary import _CONTEXT, _FIELDS, _QUEUE, _SERVER, _ORIGINAL_PFWE
from research.gt3.pfwe_ownership import inspect_staged
from research.gt3.reloc_hooks import guest_symbols


@unittest.skipUnless(shutil.which('clang') and shutil.which('ld.lld'), 'cross tools required')
class OwnershipTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.arena = Arena(0x1800000, 0x8000)
        cls.elf = build_late_guest(cls.arena)
        _, cls.code = load_segment(cls.elf, cls.arena)
        path = Path(__file__).resolve().parents[1] / 'research/gt3/native-patch-plan.json'
        manifest = integration_plan(cls.elf, json.loads(path.read_text()), worker_entry='late-pfim')
        cls.hooks = tuple((int(h['address'],16), int(h['original'],16), int(h['proposed'],16)) for h in manifest['hooks'])
        cls.target = guest_symbols(cls.elf)['native_ignore']

    def setUp(self):
        self.p = Mock(spec=['info', 'words'])
        self.p.info.return_value = (IDENTITY, 1)
        self.mem = {}
        self.p.words.side_effect = lambda addresses: tuple(self.mem.get(a,0) for a in addresses)
        self.node = SimpleNamespace(peer=self.p, verify_staged=Mock(return_value=True),
                                    plan=Prepared(self.p, self.arena, self.elf, self.code, self.hooks))
        self.fields(magic0=0xac1dcafe, magic1=0xdeadbeaf, server_id=0x45574650,
                    recv_buffer=0x004aaf40, server_buffer=0x004aaf40,
                    server_queue=_QUEUE, queue_registered=_SERVER, server_handler=_ORIGINAL_PFWE)

    def fields(self, **values):
        self.mem.update({_CONTEXT+_FIELDS[k]:v for k,v in values.items()})

    def test_staged_hooks_do_not_prove_registration(self):
        row = inspect_staged(self.node)
        self.assertEqual(row.registration, 'original-handler-registered')
        self.assertFalse(row.suppression_observed)
        self.assertTrue(row.worker_not_started)
        self.assertFalse(row.publication_allowed)
        self.assertEqual(self.node.verify_staged.call_count,2)

    def test_suppression_descriptor_is_not_authorization(self):
        self.fields(server_handler=self.target)
        row = inspect_staged(self.node)
        self.assertTrue(row.suppression_observed)
        self.assertFalse(row.exclusive_delivery_proven)
        self.assertFalse(row.publication_allowed)

    def test_unrecognized_handler(self):
        self.fields(server_handler=4)
        self.assertEqual(inspect_staged(self.node).registration,'unexpected-handler-registered')

    def test_unverified_queue(self):
        self.fields(server_queue=0)
        self.assertEqual(inspect_staged(self.node).registration,'unverified')

    def test_activity_never_authorizes_delivery(self):
        self.fields(queue_pending=1, server_handler=self.target)
        row = inspect_staged(self.node)
        self.assertTrue(row.activity_observed)
        self.assertFalse(row.publication_allowed)

    def test_changing_descriptor(self):
        calls = 0
        def words(addresses):
            nonlocal calls
            calls += 1
            if calls == 3:
                self.fields(server_handler=self.target)
            return tuple(self.mem.get(a,0) for a in addresses)
        self.p.words.side_effect = words
        row = inspect_staged(self.node)
        self.assertEqual(row.registration,'changing')
        self.assertFalse(row.suppression_observed)

    def test_staging_verification_failure(self):
        self.node.verify_staged.side_effect = InstallRejected('changed')
        with self.assertRaises(InstallRejected):
            inspect_staged(self.node)
        self.p.words.assert_not_called()

    def test_running_rejected(self):
        self.p.info.return_value=(IDENTITY,0)
        with self.assertRaisesRegex(InstallRejected,'paused'):
            inspect_staged(self.node)

    def test_mismatched_manifest(self):
        self.node.plan=Prepared(self.p,self.arena,self.elf,self.code,self.hooks[:-1])
        with self.assertRaisesRegex(InstallRejected,'manifest'):
            inspect_staged(self.node)
        self.p.words.assert_not_called()


if __name__ == '__main__':
    unittest.main()
