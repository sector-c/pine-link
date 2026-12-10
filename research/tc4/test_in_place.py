import tempfile
import unittest
from pathlib import Path

from research.cobra_native_in_place import startup_ini
from research.tc4 import in_place


def cabinet(base, *, absolute=False, gameid='NM00032'):
    data = base/'emu'; (data/'inis').mkdir(parents=True); (data/'memcards').mkdir()
    (data/'inis/PCSX2.ini').write_text('[EmuCore]\nEnablePINE=true\nPINESlot=28011\n')
    (data/'memcards/dongle.ps2').write_bytes(b'd')
    roms = base/'roms'; game = roms/'NM00032'; game.mkdir(parents=True)
    for name in ('TC4LOAD', 'NM00032.chd'): (game/name).write_bytes(b'x')
    media = str(game/'NM00032.chd') if absolute else 'NM00032.chd'
    manifest = roms/'NM00032-JP.acgame'
    manifest.write_text(f'[game]\ngameid={gameid}\nplatform=super256\n[data]\nsubdir=NM00032\nelf=TC4LOAD\n'
                        f'dongle=dongle.ps2\nmediasrc={media}\nmedia=HDD\n')
    return data, manifest


class InPlaceTests(unittest.TestCase):
    def test_relative_and_absolute_manifest_paths(self):
        for absolute in (False, True):
            with tempfile.TemporaryDirectory() as t:
                data, manifest = cabinet(Path(t), absolute=absolute)
                _, assets = in_place.inspect_source(data, manifest, 0)
                self.assertEqual(assets['mediasrc'], manifest.parent/'NM00032'/'NM00032.chd')
                self.assertEqual(assets['elf'].name, 'TC4LOAD')
                self.assertEqual(assets['dongle'], data/'memcards'/'dongle.ps2')
                self.assertNotIn('sram', assets)

    def test_pcsx2_repeated_list_keys_accepted(self):
        with tempfile.TemporaryDirectory() as t:
            data, manifest = cabinet(Path(t))
            (data/'inis/PCSX2.ini').write_text('[EmuCore]\nEnablePINE=true\nPINESlot=28011\n'
                                               '[GameList]\nRecursivePaths=C:/a\nRecursivePaths=D:/b\n')
            _, assets = in_place.inspect_source(data, manifest, 0)
            self.assertEqual(assets['dongle'], data/'memcards'/'dongle.ps2')

    def test_other_games_refused(self):
        with tempfile.TemporaryDirectory() as t:
            data, manifest = cabinet(Path(t), gameid='NM00021')
            with self.assertRaises(RuntimeError): in_place.inspect_source(data, manifest, 0)

    def test_startup_override_per_role(self):
        raw = b'[UI]\nStartPaused=false\n[JVS]\nLightgunLinkAs2P=true\n'
        for role, expect in ((0, b'LightgunLinkAs2P=false'), (1, b'LightgunLinkAs2P=true')):
            out = startup_ini(raw, in_place.startup(role))
            self.assertIn(expect, out); self.assertIn(b'StartPaused=true', out)
            self.assertIn(b'FrameAdvance=Keyboard/N', out); self.assertEqual(out.count(b'LightgunLinkAs2P'), 1)


if __name__ == '__main__':
    unittest.main()
