import configparser
from contextlib import nullcontext
import json
import os
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch, Mock

import cabinet_prepare as cp
import cabinet_launch as cl
import cobra_sram as cs


class TestCabinetPrepare(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.game = self.root/'library'
        self.game.mkdir()
        self.manifest = self.game/'NM00021.acgame'
        self.manifest.write_text('[game]\ngameid=NM00021\n[data]\nsubdir=\nmedia=HDD\nmediasrc=cbr1-ha.chd\ndongle=original.ps2\n')
        self.chd = self.game/'cbr1-ha.chd'
        self.chd.write_bytes(b'MComprHD' + b'fixture')
        (self.game/'boot.elf').write_bytes(b'boot fixture')
        self.table = tuple(range(256))
        image = bytearray(cs.SIZE)
        for base in cs.RECORDS:
            struct.pack_into('<I', image, base+cs.MARKER_OFFSET, cs.MARKER)
            struct.pack_into('<H', image, base+cs.CHECKSUM_OFFSET,
                             cs.checksum(image[base:base+cs.CHECKSUM_OFFSET], self.table))
        self.sram = self.game/'sram.bin'
        self.sram.write_bytes(image)
        self.elf = self.root/'CBRLOAD'
        self.elf.write_bytes(b'not a real game executable')
        self.exes = []
        self.bios = self.root/'shared_bios'
        self.cards = self.root/'shared_cards'
        self.bios.mkdir(); self.cards.mkdir()
        (self.bios/'arcade.rom').write_bytes(b'bios fixture')
        (self.bios/'arcade.nvm').write_bytes(b'nvm fixture')
        (self.cards/'original.ps2').write_bytes(b'dongle fixture')
        for i in (1, 2):
            install = self.root/f'install{i}'
            install.mkdir()
            exe = install/'pcsx2x6.exe'
            exe.write_bytes(b'exe fixture')
            self.exes.append(exe)
            (install/'portable.ini').touch()
            (install/'inis').mkdir()
            (install/'inis'/'PCSX2.ini').write_text(
                f'[EmuCore]\nEnablePINE=false\nPINESlot=28011\n[Folders]\nBios={self.bios}\nMemoryCards={self.cards}\n'
                '[Filenames]\nBIOS=arcade.rom\n[USB1]\nType=guncon2\n[UI]\nStartPaused=true\nMainWindowGeometry=old-screen\nMainWindowState=old-layout\n'
                '[GameList]\nRecursivePaths=A\nRecursivePaths=B\n')
        self.output = self.root/'pine_cabinets'

    def plan(self):
        # Synthetic checksum table, not a claim of native SRAM validation.
        with patch.object(cp, 'load_table', return_value=self.table):
            return cp.build_plan(self.exes, self.manifest, self.elf, 'jp', self.output)

    def test_full_provision_and_source_preservation(self):
        before = {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        report, files, sources = self.plan()
        self.assertFalse(self.output.exists())
        cp.provision(self.output, report, files, sources)
        self.assertEqual(json.loads((self.output/'pine_session.json').read_text()), report)
        for i in (1, 2):
            root = self.output/f'pine_cabinet_pcb{i}'
            self.assertEqual(cs.inspect((root/'pine_game'/f'pine_sram_pcb{i}.bin').read_bytes(), self.table), i)
            cfg = configparser.ConfigParser(); cfg.read(root/'inis'/'PCSX2.ini')
            self.assertEqual(cfg.getint('EmuCore', 'PINESlot'), 28010+i)
            self.assertTrue(cfg.getboolean('EmuCore', 'EnablePINE'))
            self.assertFalse(cfg.getboolean('UI', 'StartPaused'))
            self.assertFalse(cfg.has_option('UI', 'MainWindowGeometry'))
            self.assertFalse(cfg.has_option('UI', 'MainWindowState'))
            self.assertEqual(cfg.get('USB1','Type'), 'guncon2')
            self.assertEqual(cfg.get('Folders','MemoryCards'), 'memcards')
            game = configparser.ConfigParser(); game.read(root/f'pine_NM00021_pcb{i}.acgame')
            self.assertEqual((root/'pine_game'/game.get('data','mediasrc')).resolve(), self.chd)
            self.assertEqual((root/'bios'/'arcade.nvm').read_bytes(), b'nvm fixture')
            self.assertFalse(any(root.rglob('*.chd')))
        self.assertFalse(os.path.samefile(self.output/'pine_cabinet_pcb1/memcards/pine_dongle_pcb1.ps2', self.output/'pine_cabinet_pcb2/memcards/pine_dongle_pcb2.ps2'))
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        with self.assertRaises(FileExistsError):
            cp.provision(self.output, report, files, sources)

    def prepared(self):
        report, files, sources = self.plan()
        cp.provision(self.output, report, files, sources)
        return report

    def launch_plan(self):
        with patch.object(cl, 'load_table', return_value=self.table):
            return cl.launch_plans(self.output, self.elf)

    def test_portable_launch_plans(self):
        report = self.prepared()
        revision, plans = self.launch_plan()
        self.assertEqual(revision, 'jp')
        self.assertEqual([list(p.argv) for p in plans], [[str(self.output/r['argv'][0]), *r['argv'][1:-1], str(self.output/r['argv'][-1])] for r in report['cabinets']])
        self.assertEqual([p.port for p in plans], [28011, 28012])
        self.assertTrue(all(p.data_root == p.profile for p in plans))
        self.assertNotEqual(plans[0].argv[0], plans[1].argv[0])

    def test_launch_rejects_changed_folder_and_role(self):
        self.prepared()
        root = self.output/'pine_cabinet_pcb1'
        ini = root/'inis'/'PCSX2.ini'
        original = ini.read_text()
        ini.write_text(original.replace('MemoryCards=memcards', f'MemoryCards={self.cards}'))
        with self.assertRaises(ValueError):
            self.launch_plan()
        ini.write_text(original)
        sram = root/'pine_game'/'pine_sram_pcb1.bin'
        sram.write_bytes(cs.prepare(sram.read_bytes(), self.table, 2))
        with self.assertRaisesRegex(ValueError, 'SRAM role changed'):
            self.launch_plan()

    def test_launch_rejects_mismatched_port_and_media(self):
        self.prepared()
        root = self.output/'pine_cabinet_pcb1'
        ini = root/'inis'/'PCSX2.ini'
        original = ini.read_text()
        ini.write_text(original.replace('PINESlot=28011', 'PINESlot=28012'))
        with self.assertRaises(ValueError):
            self.launch_plan()
        ini.write_text(original)
        manifest = root/'pine_NM00021_pcb1.acgame'
        other = self.game/'other.chd'
        other.write_bytes(b'MComprHDother')
        manifest.write_text(manifest.read_text().replace(cp.media_reference(self.chd, root/'pine_game'), other.as_posix()))
        with self.assertRaisesRegex(ValueError, 'external CHD'):
            self.launch_plan()

    def test_launch_rejects_new_portable_redirect_and_overrides(self):
        self.prepared()
        root = self.output/'pine_cabinet_pcb1'
        marker = root/'portable.txt'
        marker.write_text('elsewhere')
        with self.assertRaisesRegex(ValueError, 'portable data root changed'):
            self.launch_plan()
        marker.unlink()
        settings = root/'gamesettings'
        settings.mkdir()
        (settings/'NM00021_0.ini').write_text('[EmuCore]\nEnablePINE=false\n')
        with self.assertRaisesRegex(ValueError, 'per-game settings'):
            self.launch_plan()

    def mock_windows(self, *, wrong_revision=False, close_fails=False, relay=True):
        # Exercise orchestration only; these are not native jobs, sockets or VMs.
        jp, ex = SimpleNamespace(id='cobra.jp'), SimpleNamespace(id='cobra.ex')
        events = []
        self.events = events
        class Cohort:
            def __init__(inner, _exe, _pairs, *, preflight, instance_env):
                inner.plans = preflight(None, ())
                inner.state = 'new'
                self.assertEqual(set(instance_env), {p.profile for p in inner.plans})
            def start(inner):
                events.append('start'); inner.state = 'running'
            def wait_ready(inner, port, *, timeout):
                events.append(port)
            def close(inner):
                events.append('close')
                if close_fails:
                    raise RuntimeError('unconfirmed disposal')
                inner.state = 'closed'
        def readonly(*args, **kwargs):
            events.append('readiness')
            return {'revision': 'cobra.ex' if wrong_revision else 'cobra.jp',
                    'cabinet_endpoints': ['28011', '28012']}
        def relay_test(*args, **kwargs):
            events.append('relay')
            with self.assertRaises(RuntimeError):
                kwargs['startup']((), profile=ex)
            self.assertIs(kwargs['startup']((), profile=jp).profile, jp)
        modules = {
            'platforms.windows_cohort': SimpleNamespace(QualificationCohort=Cohort, check_private_profile=Mock()),
            'platforms.windows_native': SimpleNamespace(lock_profile=lambda path: SimpleNamespace(close=lambda: events.append('unlock'))),
            'platforms.windows_paths': SimpleNamespace(scan_tree=Mock()),
            'hub.console': SimpleNamespace(ShutdownController=lambda shutdown: nullcontext()),
            'hub.cobra_qualification': SimpleNamespace(read_only_check=readonly, relay_check=relay_test),
            'research.cobra_continuous_session': SimpleNamespace(Startup=lambda clients, profile: SimpleNamespace(profile=profile)),
            'arcade_profiles': SimpleNamespace(JP=jp, EX=ex),
        }
        with patch.dict(sys.modules, modules), patch.object(sys, 'platform', 'win32'), patch.object(cl, 'load_table', return_value=self.table):
            cl.run_windows(self.output, self.elf, self.root/'pine_evidence', 130, 180, relay)

    def test_mock_owned_launch_readiness_then_relay(self):
        self.prepared()
        self.mock_windows()
        self.assertEqual(self.events, ['start', 28011, 28012, 'readiness', 'relay', 'close', 'unlock'])
        self.assertFalse((self.output/'pine_run_pending.json').exists())

    def test_mock_revision_mismatch_prevents_relay(self):
        self.prepared()
        with self.assertRaisesRegex(RuntimeError, 'native revision or role'):
            self.mock_windows(wrong_revision=True)
        self.assertNotIn('relay', self.events)
        self.assertFalse((self.output/'pine_run_pending.json').exists())

    def test_mock_uncertain_disposal_retains_marker(self):
        self.prepared()
        with self.assertRaisesRegex(RuntimeError, 'unconfirmed disposal'):
            self.mock_windows(close_fails=True, relay=False)
        self.assertTrue((self.output/'pine_run_pending.json').exists())
        self.assertNotIn('relay', self.events)

    def test_move_whole_library_and_group(self):
        self.prepared()
        moved = self.root/'moved'; moved.mkdir()
        new_group = moved/self.output.name
        self.output.rename(new_group)
        self.game.rename(moved/self.game.name)
        with patch.object(cl, 'load_table', return_value=self.table):
            revision, plans = cl.launch_plans(new_group, self.elf)
            verified = cl.verify_media(new_group, cl.read_metadata(new_group))
            bound = cl.bind_manifests(plans, verified[0])
            _, active = cl.launch_plans(new_group, self.elf, verified=verified, bound=bound)
        self.assertEqual(revision, 'jp')
        self.assertEqual(verified[0], moved/'library'/self.chd.name)
        self.assertTrue(all(p.profile.parent == new_group for p in active))
        self.assertTrue(all(Path(p.argv[-1]).name.startswith('pine_launch_') for p in active))

    def test_explicit_relocated_media_and_wrong_digest(self):
        self.prepared()
        moved = self.root/'new_library'; moved.mkdir()
        replacement = moved/self.chd.name
        self.chd.rename(replacement)
        with patch.object(cl, 'load_table', return_value=self.table):
            with self.assertRaisesRegex(ValueError, 'supply --media'):
                cl.launch_plans(self.output, self.elf)
            _, plans = cl.launch_plans(self.output, self.elf, media_override=replacement)
            bound = cl.bind_manifests(plans, replacement)
            _, active = cl.launch_plans(self.output, self.elf, media_override=replacement, bound=bound)
            self.assertEqual([Path(p.argv[-1]) for p in active], list(bound))
            wrong = moved/'wrong.chd'; wrong.write_bytes(b'MComprHDwrong')
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                cl.launch_plans(self.output, self.elf, media_override=wrong)
            bound[0].write_text('changed')
            with self.assertRaisesRegex(ValueError, 'manifest changed'):
                cl.launch_plans(self.output, self.elf, media_override=replacement, bound=bound)

    def test_legacy_group_supported_without_rebind(self):
        report = self.prepared()
        report['schema'] = 1; del report['media']
        for row in report['cabinets']:
            for field in ('directory', 'manifest'):
                row[field] = str(self.output/row[field])
            row['argv'][0] = str(self.output/row['argv'][0]); row['argv'][-1] = row['manifest']
            row['chd'] = str(self.chd)
            path = Path(row['manifest'])
            cfg = cp.config(path.read_text())
            cp.set_value(cfg, 'data', 'mediasrc', str(self.chd))
            path.write_bytes(cp.encoded(cfg))
        (self.output/'pine_session.json').write_text(json.dumps(report))
        self.assertEqual(self.launch_plan()[0], 'jp')
        with self.assertRaisesRegex(ValueError, 'legacy group'):
            cl.launch_plans(self.output, self.elf, media_override=self.chd)

    def test_defaults_do_not_depend_on_working_directory(self):
        import cabinet_launch as launcher
        elsewhere = self.root/'unrelated_cwd'
        elsewhere.mkdir()
        root_script = Path(cp.__file__).resolve().parent
        seen = []
        def capture(group, cbrload, evidence, timeout, seconds, relay, media_override):
            seen.append((group, evidence))
        old = Path.cwd()
        try:
            os.chdir(elsewhere)
            with patch.object(launcher, 'run_windows', side_effect=capture):
                self.assertEqual(launcher.main(['--cbrload', str(self.elf), '--confirm-experimental-launch']), 0)
        finally:
            os.chdir(old)
        self.assertEqual(seen[0][0], root_script/'pine_cabinets')
        self.assertEqual(seen[0][1].parent, root_script)
        self.assertTrue(seen[0][1].name.startswith('pine_evidence_'))
        self.assertFalse(seen[0][1].exists())

    def test_source_drift_aborts_before_writes(self):
        report, files, sources = self.plan()
        self.sram.write_bytes(b'changed')
        with self.assertRaises(RuntimeError):
            cp.provision(self.output, report, files, sources)
        self.assertFalse(self.output.exists())

    def test_wrong_cbrload_rejected(self):
        with self.assertRaisesRegex(ValueError, 'CBRLOAD'):
            cp.build_plan(self.exes, self.manifest, self.elf, 'jp', self.output)
        self.assertFalse(self.output.exists())

    def test_bad_sram_and_bad_chd_rejected(self):
        saved = self.sram.read_bytes()
        self.sram.write_bytes(b'bad')
        with self.assertRaisesRegex(ValueError, '32 KiB'):
            self.plan()
        self.sram.write_bytes(saved)
        self.chd.write_bytes(b'bad media')
        with self.assertRaisesRegex(ValueError, 'CHD header'):
            self.plan()
        self.assertFalse(self.output.exists())

    def test_hardlinked_media_refused(self):
        os.link(self.chd, self.game/'alias.chd')
        with self.assertRaisesRegex(ValueError, 'independent regular file'):
            self.plan()

    def test_existing_output_refused(self):
        self.output.mkdir()
        (self.output/'user.txt').write_text('keep')
        with self.assertRaises(ValueError):
            self.plan()
        self.assertEqual((self.output/'user.txt').read_text(), 'keep')

    def test_interrupted_copy_never_publishes_completion(self):
        report, files, sources = self.plan()
        with patch.object(cp.shutil, 'copyfileobj', side_effect=OSError('interrupted')):
            with self.assertRaises(OSError):
                cp.provision(self.output, report, files, sources)
        self.assertTrue(self.output.is_dir())
        self.assertFalse((self.output/'pine_session.json').exists())


if __name__ == '__main__':
    unittest.main()
