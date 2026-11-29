"""Synthetic assets only; no emulator boot or linked gameplay."""
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import cabinet_launch as cl
import cabinet_migrate as cm
from tests import test_cabinet_prepare as fixtures


class TestCabinetMigration(unittest.TestCase):
    setUp = fixtures.TestCabinetPrepare.setUp
    plan = fixtures.TestCabinetPrepare.plan
    prepared = fixtures.TestCabinetPrepare.prepared

    def migrate(self, **kwargs):
        with patch.object(cl, 'load_table', return_value=self.table):
            return cm.migrate(self.output, self.root/'pine_migrated', self.elf,
                              self.chd, confirmed=True, **kwargs)

    def test_copy_preserves_independent_state_and_rebinds_media(self):
        self.prepared()
        cabinet = self.output/'pine_cabinet_pcb1'
        (cabinet/'memcards'/'extra.ps2').write_bytes(b'saved progress')
        (cabinet/'pine_launch_0123456789abcdef0123456789abcdef.acgame').write_bytes(b'old launch')
        (self.output/cm.GROUP_LOCK).touch()
        before = {p: p.read_bytes() for p in self.output.rglob('*') if p.is_file()}
        # Destination is deliberately at a different relative depth.
        parent = self.root/'new_parent'
        parent.mkdir()
        target = parent/'pine_migrated'
        with patch.object(cl, 'load_table', return_value=self.table):
            result = cm.migrate(self.output, target, self.elf, self.chd, confirmed=True)
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        self.assertEqual((target/'pine_cabinet_pcb1/memcards/extra.ps2').read_bytes(), b'saved progress')
        for i in (1, 2):
            relative = Path(f'pine_cabinet_pcb{i}/pine_game/pine_sram_pcb{i}.bin')
            self.assertEqual((target/relative).read_bytes(), (self.output/relative).read_bytes())
            self.assertFalse(os.path.samefile(target/relative, self.output/relative))
        self.assertFalse((target/cm.PENDING).exists())
        self.assertFalse((target/cm.GROUP_LOCK).exists())
        self.assertFalse(any(target.rglob('pine_launch_*.acgame')))
        self.assertFalse(any(target.rglob('*.chd')))
        self.assertFalse(result['native_windows_qualified'])
        with patch.object(cl, 'load_table', return_value=self.table):
            self.assertEqual(cl.launch_plans(target, self.elf)[0], 'jp')

    def test_pending_source_refused_without_destination(self):
        self.prepared()
        (self.output/cm.PENDING).write_text('{}')
        with self.assertRaisesRegex(ValueError, 'outstanding'):
            self.migrate()
        self.assertFalse((self.root/'pine_migrated').exists())

    def test_legacy_refused(self):
        self.prepared()
        path = self.output/cm.METADATA
        data = json.loads(path.read_text())
        data['schema'] = 1
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, 'schema-2'):
            self.migrate()

    def test_existing_destination_not_adopted(self):
        self.prepared()
        target = self.root/'pine_migrated'
        target.mkdir()
        (target/'sentinel').write_bytes(b'keep')
        with self.assertRaisesRegex(ValueError, 'new non-overlapping'):
            self.migrate()
        self.assertEqual((target/'sentinel').read_bytes(), b'keep')

    def test_wrong_media_refused_before_copy(self):
        self.prepared()
        self.chd.write_bytes(b'MComprHDdifferent')
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            self.migrate()
        self.assertFalse((self.root/'pine_migrated').exists())

    def test_copy_failure_leaves_destination_blocked(self):
        self.prepared()
        with patch.object(cm, 'copy_checked', side_effect=OSError('simulated copy failure')):
            with self.assertRaisesRegex(OSError, 'simulated'):
                self.migrate()
        target = self.root/'pine_migrated'
        self.assertTrue((target/cm.PENDING).exists())
        self.assertFalse((target/cm.METADATA).exists())

    def test_unknown_group_entry_refused(self):
        self.prepared()
        (self.output/'unexpected.txt').write_bytes(b'do not discard')
        with self.assertRaisesRegex(ValueError, 'unrecognized'):
            self.migrate()

    def test_hardlinked_source_refused(self):
        self.prepared()
        original = self.output/'pine_cabinet_pcb1/memcards/pine_dongle_pcb1.ps2'
        alias = original.with_name('alias.ps2')
        try:
            os.link(original, alias)
        except OSError as exc:
            self.skipTest(f'hardlinks unavailable: {exc}')
        with self.assertRaisesRegex(ValueError, 'independent'):
            self.migrate()
        self.assertFalse((self.root/'pine_migrated').exists())


    @unittest.skipUnless(os.name == 'nt', 'native Windows ACL evidence')
    def test_native_private_roots_and_source_dacl_unchanged(self):
        from platforms.windows_cohort import check_private_profile
        from platforms.windows_profile import inspect_dacl
        self.prepared()
        roots = [self.output, *(self.output/name for name in cm.CABINETS)]
        original = [inspect_dacl(path) for path in roots]
        self.migrate()
        target = self.root/'pine_migrated'
        for path in [target, *(target/name for name in cm.CABINETS)]:
            check_private_profile(path)
        self.assertEqual([inspect_dacl(path) for path in roots], original)

    def test_relocated_chd_with_missing_original_path(self):
        self.prepared()
        new_media = self.root/'moved.chd'
        self.chd.rename(new_media)
        target = self.root/'pine_migrated'
        with patch.object(cl, 'load_table', return_value=self.table):
            cm.migrate(self.output, target, self.elf, new_media, confirmed=True)
            self.assertEqual(cl.launch_plans(target, self.elf)[0], 'jp')

    def test_embedded_chd_refused(self):
        self.prepared()
        (self.output/'pine_cabinet_pcb1'/'extra.CHD').write_bytes(b'MComprHDextra')
        with self.assertRaisesRegex(ValueError, 'CHD must remain external'):
            self.migrate()
        self.assertFalse((self.root/'pine_migrated').exists())

    def test_final_validation_failure_leaves_pending_marker(self):
        self.prepared()
        original = cm.launch_plans
        def fail_destination(group, *args, **kwargs):
            if group != self.output:
                self.assertNotIn('media_override', kwargs)
                raise ValueError('simulated final validation failure')
            return original(group, *args, **kwargs)
        with patch.object(cm, 'launch_plans', side_effect=fail_destination):
            with self.assertRaisesRegex(ValueError, 'final validation failure'):
                self.migrate()
        target = self.root/'pine_migrated'
        self.assertTrue((target/cm.PENDING).exists())
        self.assertTrue((target/cm.METADATA).exists())

    def test_source_changes_during_copy_leave_pending_marker(self):
        self.prepared()
        original = cm.copy_checked
        def mutate_after_copy(source, target, expected):
            original(source, target, expected)
            if source.name == 'pine_sram_pcb1.bin':
                source.write_bytes(source.read_bytes() + b'changed')
        with patch.object(cm, 'copy_checked', side_effect=mutate_after_copy):
            with self.assertRaisesRegex(RuntimeError, 'source changed'):
                self.migrate()
        target = self.root/'pine_migrated'
        self.assertTrue((target/cm.PENDING).exists())
        self.assertFalse((target/cm.METADATA).exists())


if __name__ == '__main__':
    unittest.main()
