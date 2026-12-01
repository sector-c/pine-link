"""Private settings and per-game cards, without modifying any user profile."""
import configparser
from pathlib import Path
import tempfile
import unittest

from adapters.gt3.startup import PreparedSlot, SetupRejected, prepare_private_pcsx2_profile


class PrivateProfileTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.source=self.root/'original-profile'
        (self.source/'inis').mkdir(parents=True)
        (self.source/'bios').mkdir()
        (self.source/'bios'/'user.bin').write_bytes(b'private bios')
        (self.source/'inis'/'PCSX2.ini').write_text(
            '[UI]\nSetupWizardIncomplete = true\n[Folders]\nBios = bios\nPatches = patches\nMemoryCards = memcards\n'
            '[EmuCore]\nHostFs = false\nEnablePatches = false\nEnablePINE = true\nPINESlot = 7777\n')
        self.stage=self.root/'game'
        self.stage.mkdir()
        patch=self.stage/'loader.pnach'
        patch.write_text('patch=1,EE,00308E10,word,00352F80\n')
        self.prepared=PreparedSlot(2,self.stage,self.stage/'media',self.stage/'media/GT3.iso',patch,'original-only')

    def test_private_per_game_hostfs_and_empty_cards(self):
        before=(self.source/'inis'/'PCSX2.ini').read_bytes()
        home=prepare_private_pcsx2_profile(self.prepared,self.source,pine_port=7652)
        ini=home/'PCSX2'/'inis'/'PCSX2.ini'
        config=configparser.ConfigParser()
        config.read(ini)
        self.assertEqual(config.get('EmuCore','HostFs'),'true')
        self.assertEqual(config.get('EmuCore','EnablePatches'),'true')
        self.assertEqual(config.getint('EmuCore','PINESlot'),7652)
        self.assertEqual(config.get('Folders','MemoryCards'),'memcards')
        self.assertEqual(list((home/'PCSX2'/'memcards').iterdir()),[])
        self.assertEqual((home/'PCSX2'/'bios'/'user.bin').read_bytes(),b'private bios')
        self.assertEqual((self.source/'inis'/'PCSX2.ini').read_bytes(),before)
        with self.assertRaises(SetupRejected):
            prepare_private_pcsx2_profile(self.prepared,self.source,pine_port=7652)

    def test_invalid_profile_rejected_before_side_effects(self):
        with self.assertRaises(SetupRejected):
            prepare_private_pcsx2_profile(self.prepared,self.root,pine_port=7652)
        with self.assertRaises(SetupRejected):
            prepare_private_pcsx2_profile(self.prepared,self.source,pine_port=65536)
        self.assertFalse((self.stage/'config').exists())


if __name__=='__main__': unittest.main()
