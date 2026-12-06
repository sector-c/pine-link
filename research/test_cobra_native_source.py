"""Source manifest compatibility without relaxing private-profile checks."""
from pathlib import Path
import struct
import tempfile
import unittest

from platforms.windows_profiles import validate_arcade
from research.cobra_native_source import inspect_source, copy_manifest, source_path


class SourceManifestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.data = self.root/'emulator'
        (self.data/'inis').mkdir(parents=True)
        (self.data/'memcards').mkdir()
        (self.data/'inis/PCSX2.ini').write_text('[Folders]\nMemoryCards=memcards\n')
        (self.data/'memcards/dongle.ps2').write_bytes(b'original dongle')
        (self.data/'memcards/card.ps2').write_bytes(b'original card')
        self.game = self.root/'roms'/'NM00021'
        self.game.mkdir(parents=True)
        (self.game/'boot.elf').write_bytes(b'original boot')
        raw = bytearray(32768)
        for off in (0, 0x1360):
            struct.pack_into('<I', raw, off+0x1354, 0xaa55aa55)
        (self.game/'sram.bin').write_bytes(raw)
        self.media = self.root/'media'/'cobra.chd'
        self.media.parent.mkdir()
        self.media.write_bytes(b'MComprHD test')
        self.manifest = self.root/'roms'/'_ACGAME'/'NM00021-EX.acgame'
        self.manifest.parent.mkdir()
        self.out = self.root/'copy'
        (self.out/'inis').mkdir(parents=True)
        (self.out/'inis/PCSX2.ini').write_bytes((self.data/'inis/PCSX2.ini').read_bytes())

    def manifest_text(self, subdir='../NM00021', media=None):
        return ('[game]\nname=Cobra\ngameid=NM00021\nplatform=256\n'
                '[data]\nsubdir='+subdir+'\nelf=boot.elf\nmediasrc='+str(self.media if media is None else media)+
                '\nsram=sram.bin\ndongle=dongle.ps2\ncard=card.ps2\nmedia=HDD\n')

    def test_external_media_and_parent_relative_subdir(self):
        self.manifest.write_text(self.manifest_text())
        before = self.manifest.read_bytes()
        with self.assertRaises(ValueError):
            validate_arcade(self.manifest.parent, self.manifest)
        cfg, assets = inspect_source(self.data, self.manifest, 0)
        snapshots = {p: p.read_bytes() for p in assets.values()}
        result = copy_manifest(self.out, self.out, cfg, assets)
        local = validate_arcade(self.out, result)
        base = result.parent/local['data']['subdir']
        for key, original in assets.items():
            folder = self.out/'memcards' if key in ('card', 'dongle') else base
            self.assertEqual((folder/local['data'][key]).read_bytes(), snapshots[original])
            self.assertEqual(original.read_bytes(), snapshots[original])
        self.assertEqual(self.manifest.read_bytes(), before)
        self.assertEqual(local['game']['name'], 'Cobra')
        self.assertEqual(local['data']['media'], 'HDD')

    def test_absolute_subdir(self):
        self.manifest.write_text(self.manifest_text(str(self.game)))
        _, assets = inspect_source(self.data, self.manifest, 0)
        self.assertEqual(assets['elf'], self.game/'boot.elf')

    def test_backslash_relative_source(self):
        self.manifest.write_text(self.manifest_text(r'..\NM00021', r'..\..\media\cobra.chd'))
        _, assets = inspect_source(self.data, self.manifest, 0)
        self.assertEqual(assets['mediasrc'], self.media)

    def test_empty_subdir_uses_manifest_parent(self):
        self.manifest = self.game/'cobra.acgame'
        self.manifest.write_text(self.manifest_text(''))
        _, assets = inspect_source(self.data, self.manifest, 0)
        self.assertEqual(assets['sram'], self.game/'sram.bin')

    def test_wrong_role_fails_without_copy(self):
        self.manifest.write_text(self.manifest_text())
        with self.assertRaisesRegex(RuntimeError, 'PCB2'):
            inspect_source(self.data, self.manifest, 1)
        self.assertFalse((self.out/'pinelink-cobra-game').exists())

    def test_missing_media_names_field(self):
        self.manifest.write_text(self.manifest_text(media='missing.chd'))
        with self.assertRaisesRegex(ValueError, 'mediasrc=.*missing.chd'):
            inspect_source(self.data, self.manifest, 0)

    def test_network_and_drive_relative_rejected(self):
        for path in (r'\\server\share\media.chd', r'D:media.chd'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                source_path(self.game, path, 'mediasrc')

    def test_symlink_source_rejected(self):
        link = self.game/'link.chd'
        try:
            link.symlink_to(self.media)
        except OSError:
            self.skipTest('symlink creation unavailable')
        with self.assertRaisesRegex(ValueError, 'symlink'):
            source_path(self.game, 'link.chd', 'mediasrc')
