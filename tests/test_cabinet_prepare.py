import configparser
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import cabinet_prepare as cp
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
                '[Filenames]\nBIOS=arcade.rom\n[USB1]\nType=guncon2\n[UI]\nStartPaused=true\n'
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
            self.assertEqual(cfg.get('USB1','Type'), 'guncon2')
            self.assertEqual(cfg.get('Folders','MemoryCards'), 'memcards')
            game = configparser.ConfigParser(); game.read(root/f'pine_NM00021_pcb{i}.acgame')
            self.assertEqual(Path(game.get('data','mediasrc')), self.chd)
            self.assertEqual((root/'bios'/'arcade.nvm').read_bytes(), b'nvm fixture')
            self.assertFalse(any(root.rglob('*.chd')))
        self.assertFalse(os.path.samefile(self.output/'pine_cabinet_pcb1/memcards/pine_dongle_pcb1.ps2', self.output/'pine_cabinet_pcb2/memcards/pine_dongle_pcb2.ps2'))
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        with self.assertRaises(FileExistsError):
            cp.provision(self.output, report, files, sources)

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
