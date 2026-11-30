"""Offline profile-slot persistence tests; no game files or emulators required."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import profile_slots as slots
from pine_link import main as pine_main


class ProfileSlotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / 'profiles'
        self.exe1 = self.base/'left.exe'
        self.exe2 = self.base/'right.exe'
        self.manifest = self.base/'cobra.acgame'
        for file in (self.exe1, self.exe2, self.manifest):
            file.write_bytes(b'example fixture')
        self.kwargs = dict(game='cobra-ex', emulators=[self.exe1, self.exe2],
                           manifest=self.manifest, root=self.root)

    @staticmethod
    def stub_plan(*args, **kwargs):
        output = Path(args[4])
        return ({'schema': 2, 'revision': 'ex',
                 'cabinets': [{'directory': f'pine_cabinet_pcb{i}'} for i in (1, 2)]},
                {Path('pine_cabinet_pcb1/dummy.txt'): b'one',
                 Path('pine_cabinet_pcb2/dummy.txt'): b'two'}, {})

    def create(self, slot='01', **overrides):
        kw = {**self.kwargs, **overrides, 'confirm_inactive': True}
        with patch.object(slots, 'build_plan', side_effect=self.stub_plan):
            return slots.create_profile(slot, **kw)

    def test_led_mask_binary_mapping_and_boundaries(self):
        self.assertEqual(slots.lights('01'), [True, False, False, False])
        self.assertEqual(slots.lights('05'), [True, False, True, False])
        self.assertEqual(slots.lights('08'), [False, False, False, True])
        self.assertEqual(slots.lights('15'), [True]*4)
        for bad in ('00', '0', '16', '99', '-1', '../1', '1.0', '001', ' 1'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                slots.normalized_slot(bad)

    def test_catalog_reports_all_fifteen_empty_slots_without_disk_writes(self):
        catalog = slots.catalog(self.root)
        self.assertEqual(len(catalog), 15)
        self.assertEqual([r['slot'] for r in catalog], [f'{n:02d}' for n in range(1, 16)])
        self.assertTrue(all(r['status'] == 'empty' for r in catalog))
        self.assertFalse(self.root.exists())

    def test_create_copies_two_private_groups_and_commits_profile_last(self):
        record = self.create('03', label='Cobra EX pair')
        self.assertEqual(record['slot'], '03')
        self.assertEqual(record['indicator_mask'], 3)
        self.assertEqual(record['lights'], [True, True, False, False])
        self.assertEqual(record['label'], 'Cobra EX pair')
        directory = self.root/'03'
        self.assertEqual((directory/'profile.json').is_file(), True)
        self.assertEqual((directory/'pine_cobra_ex/pine_session.json').is_file(), True)
        self.assertEqual((directory/'pine_cobra_ex/pine_cabinet_pcb1/dummy.txt').read_bytes(), b'one')
        self.assertEqual((directory/'pine_cobra_ex/pine_cabinet_pcb2/dummy.txt').read_bytes(), b'two')
        self.assertEqual(slots.catalog(self.root)[2]['slot'], '03')
        self.assertEqual(slots.catalog(self.root)[0]['status'], 'empty')

    def test_existing_slots_are_never_overwritten(self):
        self.create('07')
        before = (self.root/'07/profile.json').read_bytes()
        with patch.object(slots, 'build_plan') as build:
            with self.assertRaisesRegex(FileExistsError, 'occupied'):
                slots.create_profile('07', **self.kwargs, confirm_inactive=True)
            build.assert_not_called()
        self.assertEqual((self.root/'07/profile.json').read_bytes(), before)

    def test_preview_does_not_create_any_slot(self):
        with patch.object(slots, 'build_plan', side_effect=self.stub_plan):
            result = slots.create_profile('02', **self.kwargs, preview=True)
        self.assertEqual(result['status'], 'preview')
        self.assertEqual(result['files_to_create'], 2)
        self.assertFalse(self.root.exists())

    def test_interrupted_setup_retains_incomplete_slot_not_ready_marker(self):
        with patch.object(slots, 'build_plan', side_effect=self.stub_plan), \
             patch.object(slots, 'provision', side_effect=RuntimeError('copy interrupted')):
            with self.assertRaisesRegex(RuntimeError, 'copy interrupted'):
                slots.create_profile('04', **self.kwargs, confirm_inactive=True)
        self.assertTrue((self.root/'04').is_dir())
        self.assertFalse((self.root/'04/profile.json').exists())
        self.assertEqual(slots.catalog(self.root)[3]['status'], 'incomplete')
        with self.assertRaises(FileExistsError):
            self.create('04')

    def test_source_validation_failure_never_reserves_a_slot(self):
        with patch.object(slots, 'build_plan', side_effect=FileNotFoundError('missing dongle')):
            with self.assertRaisesRegex(FileNotFoundError, 'missing dongle'):
                slots.create_profile('12', **self.kwargs, confirm_inactive=True)
        self.assertFalse(self.root.exists())

    def test_unconfirmed_source_shutdown_rejected_without_reserving_slot(self):
        with patch.object(slots, 'build_plan') as build:
            with self.assertRaisesRegex(ValueError, 'confirm-inactive'):
                slots.create_profile('06', **self.kwargs)
            build.assert_not_called()
        self.assertFalse(self.root.exists())

    def test_unknown_games_do_not_claim_support(self):
        for value in ('gt3', 'time-crisis-3', 'cobra-other'):
            with self.subTest(game=value), self.assertRaisesRegex(ValueError, 'currently supports'):
                slots.create_profile('09', **{**self.kwargs, 'game':value}, confirm_inactive=True)
        self.assertFalse(self.root.exists())

    def test_tampered_light_metadata_is_rejected(self):
        self.create('05')
        path = self.root/'05/profile.json'
        obj = json.loads(path.read_text())
        obj['indicator_mask'] = 9
        path.write_text(json.dumps(obj))
        with self.assertRaisesRegex(ValueError, 'altered'):
            slots.catalog(self.root)

    def test_two_distinct_games_live_in_independent_slots(self):
        self.create('01')
        self.create('15', game='cobra-jp')
        self.assertTrue((self.root/'01/pine_cobra_ex').is_dir())
        self.assertTrue((self.root/'15/pine_cobra_jp').is_dir())
        self.assertEqual(slots.catalog(self.root)[-1]['game'], 'cobra-jp')

    def test_cli_help_and_list_are_available_through_pine_link(self):
        self.assertEqual(pine_main(['profile','--root',str(self.root),'list']),0)
        self.assertFalse(self.root.exists())
        self.assertEqual(pine_main(['profile','--root',str(self.root),'list','--json']),0)

    def test_media_override_and_ports_pass_to_original_preparation(self):
        media = self.base/'cbr1-ha.chd'
        media.write_bytes(b'CHD')
        captured = []
        def planned(*args, **kwargs):
            captured.append((args, kwargs))
            return self.stub_plan(*args, **kwargs)
        with patch.object(slots, 'build_plan', side_effect=planned):
            slots.create_profile('14', **self.kwargs, preview=True,
                                 media=media, ports=(29001, 29002))
        args, kw = captured[0]
        self.assertEqual(args[5], (29001, 29002))
        self.assertEqual(kw['media_paths'], (media,media))
        self.assertEqual(args[3], 'ex')


if __name__ == '__main__':
    unittest.main()
