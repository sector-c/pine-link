"""Host-independent preparation and compiled-image tests, not Windows execution."""
from pathlib import Path
import struct
import tempfile
import unittest
from arcade_profiles import EX, JP
from research.cobra_native_windows import compiled, prepare, plans, data_root


class PreparationTests(unittest.TestCase):
    def fixture(self,base,role,nested=False):
        source=base/f'source-{role}';source.mkdir();exe=source/'pcsx2x6.exe';exe.write_bytes(b'test')
        data=source/'PCSX2x6' if nested else source
        (data/'inis').mkdir(parents=True);(data/'memcards').mkdir();(data/'memcards/dongle.ps2').write_bytes(b'original')
        (data/'inis/PCSX2.ini').write_text('[UI]\nStartPaused=false\n[EmuCore]\nEnablePINE=false\nPINESlot=28011\n[Folders]\nMemoryCards=memcards\n')
        (source/'portable.txt').write_text('')
        game=base/f'game-{role}';game.mkdir();folder=game/'NM00021';folder.mkdir();(folder/'boot.elf').write_bytes(b'elf');(folder/'hdd.chd').write_bytes(b'media')
        raw=bytearray(32768)
        for off in (0,0x1360):struct.pack_into('<I',raw,off+0x1bc,role);struct.pack_into('<I',raw,off+0x1354,0xaa55aa55)
        (folder/'sram.bin').write_bytes(raw)
        manifest=game/'cobra.acgame';manifest.write_text('[game]\nname=Cobra\ngameid=NM00021\nplatform=256\n[data]\nsubdir=NM00021\nelf=boot.elf\ndongle=dongle.ps2\nmediasrc=hdd.chd\nmedia=HDD\n')
        return exe,manifest

    def test_compiled_pins(self):
        self.assertEqual(len(compiled(EX)),520);self.assertEqual(len(compiled(JP)),520);self.assertNotEqual(compiled(EX),compiled(JP))
        self.assertEqual(len(compiled(EX,'blocking')),512);self.assertEqual(len(compiled(JP,'blocking')),512)
        self.assertEqual(len(compiled(EX,'poll')),460);self.assertEqual(len(compiled(JP,'poll')),460)
        self.assertNotEqual(compiled(EX),compiled(EX,'poll'))

    def test_completion_mode(self):
        from research.cobra_native_windows import completion_mode
        self.assertEqual(completion_mode({}),'nonblocking')
        self.assertEqual(completion_mode({'PINE_COBRA_NATIVE_COMPLETION':'Blocking'}),'blocking')
        self.assertEqual(completion_mode({'PINE_COBRA_NATIVE_COMPLETION':' Poll '}),'poll')
        with self.assertRaises(RuntimeError):completion_mode({'PINE_COBRA_NATIVE_COMPLETION':'spin'})

    def test_flat_and_nested_copies_and_plans(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp);copies=[];ports=(28011,28012)
            for role in (0,1):
                exe,manifest=self.fixture(base,role,nested=bool(role));source_ini=data_root(exe.parent)/'inis/PCSX2.ini';original=source_ini.read_bytes()
                dest=base/f'copy-{role}';dest.mkdir();copies.append(prepare(dest,exe,manifest,role,ports[role]));self.assertEqual(source_ini.read_bytes(),original)
                self.assertTrue((exe.parent/'portable.txt').exists());self.assertEqual((dest/'portable.txt').exists(),role==0)
            a,b=plans(copies,ports)
            self.assertIn('-portable',a.argv);self.assertIn('-datapath',b.argv);self.assertEqual(a.data_root,a.profile);self.assertEqual(b.data_root,b.profile/'PCSX2x6')

    def test_wrong_role_fails_before_copy(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp);exe,manifest=self.fixture(base,0);dest=base/'copy';dest.mkdir()
            with self.assertRaisesRegex(RuntimeError,'PCB2'):prepare(dest,exe,manifest,1,28012)
            self.assertEqual(list(dest.iterdir()),[])

    def test_ambiguous_root(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp);exe,_=self.fixture(base,0);(exe.parent/'PCSX2x6/inis').mkdir(parents=True);(exe.parent/'PCSX2x6/inis/PCSX2.ini').touch()
            with self.assertRaisesRegex(RuntimeError,'one flat or nested'):data_root(exe.parent)
