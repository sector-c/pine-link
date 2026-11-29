"""Offline GT3 cabinet integration; no live guest or bus qualification."""
import contextlib
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import cabinet_gt3 as cg
from hub import gt3_cli as hub
from research.gt3 import managed_cli as managed


@unittest.skipUnless(sys.platform.startswith('linux'), 'GT3 cabinet manager currently Linux only')
class TestGt3Cabinets(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.exe = self.root/'pcsx2'
        self.exe.write_bytes(b'executable fixture'); self.exe.chmod(0o700)
        self.iso = self.root/'game.iso'; self.iso.write_bytes(b'ISO fixture')
        self.iso2 = self.root/'copy.iso'; self.iso2.write_bytes(self.iso.read_bytes())
        self.profiles = []
        for i in (1,2):
            p = self.root/f'profile{i}'; p.mkdir()
            (p/'bios').mkdir(); (p/'bios/ps2.bin').write_bytes(b'BIOS fixture')
            (p/'memcards').mkdir(); (p/'memcards/card.ps2').write_bytes(bytes([i]))
            (p/'inis').mkdir(); (p/'inis/PCSX2.ini').write_text('[Filenames]\nBIOS=ps2.bin\n[MemoryCards]\nSlot1_Filename=card.ps2\n[Pad1]\nType=DualShock2\n[EmuCore]\nEnablePINE=false\n')
            self.profiles.append(p)
        self.group = self.root/'pine_gt3'

    def prepare(self, embed=False):
        return cg.prepare(self.group,self.exe,(self.iso,self.iso2),self.profiles,confirmed=True,embed_media=embed)

    def test_embedded_group_relocates_without_original_iso(self):
        self.prepare(True)
        self.iso.unlink(); self.iso2.unlink()
        moved=self.root/'pine_moved'; self.group.rename(moved)
        exe, isos, profiles = cg.resolve_group(moved)
        self.assertEqual(exe,self.exe); self.assertFalse(os.path.samefile(*isos))
        for i,p in enumerate(profiles,1):
            self.assertEqual((p/'memcards/card.ps2').read_bytes(), bytes([i]))
            self.assertFalse(os.path.samefile(p/'memcards/card.ps2', self.profiles[i-1]/'memcards/card.ps2'))
            self.assertIn('EnablePINE=true',(p/'inis/PCSX2.ini').read_text())

    def test_both_launchers_use_group_and_preserve_explicit_confirmation(self):
        self.prepare()
        for cli in (managed,hub):
            with patch.object(cli,'_run',return_value=0) as run:
                self.assertEqual(cli.main(['--cabinet-group',str(self.group),'--disposable']),0)
                self.assertEqual(run.call_args.args[2],(self.iso,self.iso2))
                self.assertFalse((self.group/cg.PENDING).exists())
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                    cli.main(['--cabinet-group',str(self.group)])
                self.assertEqual(run.call_count,1)

    def test_pending_and_concurrent_group_refused(self):
        self.prepare()
        with cg.group_lease(self.group) as (_, completed):
            with self.assertRaises(OSError):
                with cg.group_lease(self.group):
                    self.fail('second lease obtained')
            completed.append(1)
        with self.assertRaisesRegex(ValueError,'unresolved'):
            cg.resolve_group(self.group)

    def test_mismatched_iso_rejected_before_copy(self):
        self.iso2.write_bytes(b'different')
        with self.assertRaisesRegex(ValueError,'SHA-256 mismatch'):
            self.prepare()
        self.assertFalse(self.group.exists())

    def test_external_profile_redirect_rejected(self):
        with (self.profiles[0]/'inis/PCSX2.ini').open('a') as out:
            out.write('[Folders]\nMemoryCards=/tmp/shared\n')
        with self.assertRaisesRegex(ValueError,'non-default folder'):
            self.prepare()
        self.assertFalse(self.group.exists())

    def test_tampered_iso_and_override_refused(self):
        self.prepare(True)
        (self.group/'pine_gt3_cabinet1/pine_game.iso').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'SHA-256 mismatch'):
            cg.resolve_group(self.group)

    def test_reopened_group_allows_default_folders(self):
        self.prepare()
        with (self.group/'pine_gt3_cabinet1/inis/PCSX2.ini').open('a') as out:
            out.write('[Folders]\nMemoryCards=memcards\n')
        cg.resolve_group(self.group)
