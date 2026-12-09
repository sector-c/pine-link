"""Source manifest compatibility without relaxing private-profile checks."""
from pathlib import Path
import struct
import tempfile
import unittest

from platforms.windows_profiles import validate_arcade
from research.cobra_native_source import inspect_source, copy_manifest, source_path, source_reference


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

    def test_windows_single_separator_is_appended_not_drive_root(self):
        from pathlib import PureWindowsPath
        base = PureWindowsPath(r'D:\Gaming\ROMs\ARCADE\SYS2X6')
        for raw in (r'\_MEDIA\NM00021', '/_MEDIA/NM00021'):
            with self.subTest(raw=raw):
                self.assertEqual(base / source_reference(raw, windows=True),
                                 base / '_MEDIA' / 'NM00021')
        self.assertEqual(source_reference(r'D:\media\cobra.chd', windows=True),
                         r'D:\media\cobra.chd')
        for raw in (r'\\server\share', '//server/share', '/\\server/share', r'D:media.chd'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                source_reference(raw, windows=True)

    def test_user_manifest_layout_both_cabinets(self):
        # Reproduce the user's actual source layout, including the initial
        # backslash in subdir and the distinct EX / EX-2P manifests.
        library = self.root/'Gaming'/'ROMs'/'ARCADE'/'SYS2X6'
        game = library/'_MEDIA'/'NM00021'
        game.parent.mkdir(parents=True)
        self.game.rename(game)
        media = game/'cobra.chd'
        self.media.rename(media)
        original = (game/'sram.bin').read_bytes()
        second = bytearray(original)
        for off in (0, 0x1360):
            struct.pack_into('<I', second, off+0x1bc, 1)
        (game/'sram-2p.bin').write_bytes(second)
        for role, suffix in ((0, ''), (1, '-2P')):
            manifest = library/f'NM00021-EX{suffix}.acgame'
            text = self.manifest_text(r'\_MEDIA\NM00021', r'\cobra.chd')
            text = text.replace('elf=boot.elf', r'elf=\boot.elf')
            if role:
                text = text.replace('sram=sram.bin', 'sram=sram-2p.bin')
            manifest.write_text(text)
            before = manifest.read_bytes()
            cfg, assets = inspect_source(self.data, manifest, role)
            self.assertEqual(assets['elf'], game/'boot.elf')
            self.assertEqual(assets['mediasrc'], media)
            self.assertEqual(assets['sram'], game/('sram-2p.bin' if role else 'sram.bin'))
            out = self.root/f'private-{role}'
            (out/'inis').mkdir(parents=True)
            (out/'inis/PCSX2.ini').write_bytes((self.data/'inis/PCSX2.ini').read_bytes())
            copied = copy_manifest(out, out, cfg, assets)
            local = validate_arcade(out, copied)
            self.assertEqual(local['data']['subdir'], 'assets')
            self.assertEqual((copied.parent/'assets'/'sram.bin').read_bytes(), bytes(second) if role else original)
            self.assertEqual(manifest.read_bytes(), before)
        self.assertEqual((game/'sram.bin').read_bytes(), original)
        self.assertEqual((game/'sram-2p.bin').read_bytes(), bytes(second))
