"""Offline Cobra media layout tests using synthetic assets."""
import os
from unittest import TestCase
from unittest.mock import patch

import cabinet_prepare as cp
import cabinet_launch as cl
import cabinet_migrate as cm
from tests import test_cabinet_prepare as fixtures


class TestCabinetMedia(TestCase):
    setUp = fixtures.TestCabinetPrepare.setUp

    def prepare(self, *, embed=False, separate=True):
        other = self.game/'copy.chd'
        other.write_bytes(self.chd.read_bytes())
        with patch.object(cp, 'load_table', return_value=self.table):
            report, files, sources = cp.build_plan(self.exes, self.manifest, self.elf, 'jp', self.output,
                media_paths=(self.chd, other) if separate else None, embed_media=embed)
        cp.provision(self.output, report, files, sources)
        return report, other

    def test_separate_external_and_relocation(self):
        report, other = self.prepare()
        self.assertEqual(report['schema'], 3)
        moved = other.with_name('moved.chd')
        other.rename(moved)
        destination = self.root/'pine_moved'
        with patch.object(cl, 'load_table', return_value=self.table):
            with self.assertRaisesRegex(ValueError, 'supply --media'):
                cl.launch_plans(self.output, self.elf)
            _, plans = cl.launch_plans(self.output, self.elf, media_override=(self.chd, moved))
            bound = cl.bind_manifests(plans, (self.chd, moved))
            cl.launch_plans(self.output, self.elf, media_override=(self.chd, moved), bound=bound)
            cm.migrate(self.output, destination, self.elf, (self.chd, moved), confirmed=True)
            cl.launch_plans(destination, self.elf)
        self.assertFalse(any(destination.rglob('*.chd')))

    def test_embedded_independent_and_migration(self):
        report, _ = self.prepare(embed=True, separate=False)
        self.assertEqual(report['schema'], 3)
        files = sorted(self.output.rglob('*.chd'))
        self.assertEqual(len(files), 2)
        self.assertFalse(os.path.samefile(*files))
        self.chd.unlink()
        destination = self.root/'pine_moved'
        with patch.object(cl, 'load_table', return_value=self.table):
            cl.launch_plans(self.output, self.elf)
            with self.assertRaisesRegex(ValueError, 'without override'):
                cl.launch_plans(self.output, self.elf, media_override=files[0])
            cm.migrate(self.output, destination, self.elf, confirmed=True)
            cl.launch_plans(destination, self.elf)
        for src, dst in zip(files, sorted(destination.rglob('*.chd'))):
            self.assertEqual(src.read_bytes(), dst.read_bytes())
            self.assertFalse(os.path.samefile(src, dst))

    def test_different_content_rejected(self):
        other = self.game/'different.chd'
        other.write_bytes(b'MComprHDdifferent')
        with patch.object(cp, 'load_table', return_value=self.table):
            with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
                cp.build_plan(self.exes, self.manifest, self.elf, 'jp', self.output, media_paths=(self.chd, other))
        self.assertFalse(self.output.exists())

    def test_modified_embedded_chd_rejected(self):
        self.prepare(embed=True)
        next(self.output.rglob('*.chd')).write_bytes(b'MComprHDchanged')
        with patch.object(cl, 'load_table', return_value=self.table):
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                cl.launch_plans(self.output, self.elf)

    def test_embedded_cross_cabinet_reference_rejected(self):
        report, _ = self.prepare(embed=True)
        import json
        report['media'][1]['reference'] = report['media'][0]['reference']
        (self.output/'pine_session.json').write_text(json.dumps(report))
        with patch.object(cl, 'load_table', return_value=self.table):
            with self.assertRaisesRegex(ValueError, 'own cabinet path'):
                cl.launch_plans(self.output, self.elf)
