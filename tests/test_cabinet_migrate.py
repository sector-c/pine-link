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


if __name__ == '__main__':
    unittest.main()
