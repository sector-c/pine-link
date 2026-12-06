"""Full two-cabinet preparation/launch planning using realistic source INIs."""
from pathlib import Path
import struct
import tempfile
import unittest

from platforms.windows_profiles import validate_ini, validate_arcade, _read_ini
from platforms.windows_paths import relative_parts
from research.cobra_native_preparation import prepare, plans, data_root
from research.cobra_native_source import inspect_source, relocate_profile_ini


class PreparationTests(unittest.TestCase):
    def fixture(self,base,role,nested=False,variant='relative'):
        source=base/f'source-{role}';source.mkdir();exe=source/'pcsx2-qt.exe';exe.write_bytes(b'test')
        data=source/'PCSX2x6' if nested else source
        (data/'inis').mkdir(parents=True)
        (data/'memcards').mkdir();(data/'bios').mkdir();(data/'gamesettings').mkdir()
        (source/'portable.txt').write_text('')
        cards=data/'memcards';bios=data/'bios';settings=data/'gamesettings'
        folders={'MemoryCards':'memcards','Bios':'bios','GameSettings':'gamesettings'}
        if variant=='absolute':
            folders.update(MemoryCards=str(cards),Bios=str(bios),GameSettings=str(settings),Logs=str(base/'outside-logs'),Cache='',Snapshots='.',InputProfiles=r'.\inputprofiles')
        elif variant=='external':
            cards=base/f'cards-{role}';cards.mkdir();bios=base/f'bios-{role}';bios.mkdir();settings=base/f'game-settings-{role}';settings.mkdir()
            folders.update(MemoryCards=str(cards),Bios=str(bios),GameSettings=str(settings),Logs='',Savestates=str(base/'old-saves'),DebuggerLayouts='')
        elif variant=='blank':
            cards=data;folders.update(MemoryCards='',Cache='',Logs='')
        (cards/'dongle.ps2').write_bytes(b'original-dongle-'+bytes([role]))
        (cards/'card.ps2').write_bytes(b'original-card-'+bytes([role]))
        (bios/'system256.8g').write_bytes(b'original-bios')
        (bios/'system256.nvm').write_bytes(b'original-nvm')
        (settings/'NM00021.ini').write_text('[Folders]\nLogs='+str(base/'logs')+'\n[MemoryCards]\nSlot1_Filename='+str(cards/'dongle.ps2')+'\n[Pad1]\nCross=Keyboard/X\n')
        ini=data/'inis/PCSX2.ini'
        ini.write_text('[UI]\nStartPaused=false\n[EmuCore]\nEnablePINE=false\nPINESlot=28011\n[Folders]\n'+''.join(f'{k}={v}\n' for k,v in folders.items())+'[Filenames]\nBIOS=system256.8g\n[MemoryCards]\nSlot1_Filename='+str(cards/'dongle.ps2')+'\nSlot3_Filename=../other.ps2\n[Pad1]\nCross=Keyboard/Z\n')
        game=base/f'game-{role}';game.mkdir();folder=game/'_MEDIA'/'NM00021';folder.mkdir(parents=True);(folder/'boot.elf').write_bytes(b'elf');(folder/'hdd.chd').write_bytes(b'media')
        raw=bytearray(32768)
        for off in (0,0x1360):struct.pack_into('<I',raw,off+0x1bc,role);struct.pack_into('<I',raw,off+0x1354,0xaa55aa55)
        (folder/'sram.bin').write_bytes(raw)
        manifest=game/'NM00021-EX.acgame';manifest.write_text('[game]\nname=Cobra\ngameid=NM00021\nplatform=256\n[data]\nsubdir=\\_MEDIA\\NM00021\nelf=boot.elf\ndongle=dongle.ps2\ncard=card.ps2\nmediasrc=hdd.chd\nmedia=HDD\n')
        sources=[ini,manifest,cards/'dongle.ps2',cards/'card.ps2',bios/'system256.8g',bios/'system256.nvm',settings/'NM00021.ini',folder/'sram.bin',folder/'boot.elf',folder/'hdd.chd']
        return exe,manifest,{p:p.read_bytes() for p in sources}

    def test_full_pair_all_folder_styles(self):
        for variant in ('relative','absolute','external','blank'):
            with self.subTest(variant=variant), tempfile.TemporaryDirectory() as temp:
                base=Path(temp);copies=[];ports=(28011,28012);snapshots={}
                for role in (0,1):
                    exe,manifest,originals=self.fixture(base,role,nested=bool(role),variant=variant)
                    snapshots.update(originals)
                    dest=base/f'copy-{role}';dest.mkdir();copies.append(prepare(dest,exe,manifest,role,ports[role]))
                    _,target,data,*_=copies[-1]
                    cfg=validate_ini(data,data/'inis/PCSX2.ini');local=validate_arcade(dest,target)
                    self.assertEqual(cfg['Pad1']['Cross'],'Keyboard/Z')
                    self.assertEqual(cfg['MemoryCards']['Slot3_Filename'],'')
                    for value in cfg['Folders'].values():relative_parts(value)
                    cards=data/cfg['Folders']['MemoryCards'];bios=data/cfg['Folders']['Bios'];settings=data/cfg['Folders']['GameSettings']
                    self.assertEqual((bios/'system256.8g').read_bytes(),b'original-bios')
                    self.assertEqual((bios/'system256.nvm').read_bytes(),b'original-nvm')
                    self.assertEqual((cards/local['data']['dongle']).read_bytes(),b'original-dongle-'+bytes([role]))
                    self.assertEqual((cards/local['data']['card']).read_bytes(),b'original-card-'+bytes([role]))
                    self.assertEqual(cfg['MemoryCards']['Slot1_Filename'],local['data']['dongle'])
                    self.assertEqual(cfg['MemoryCards']['Slot2_Filename'],local['data']['card'])
                    override=validate_ini(data,settings/'NM00021.ini')
                    self.assertFalse(override.has_section('Folders'))
                    self.assertFalse(override.has_option('MemoryCards','Slot1_Filename'))
                    self.assertEqual(override['Pad1']['Cross'],'Keyboard/X')
                    self.assertTrue((exe.parent/'portable.txt').exists())
                    self.assertEqual((dest/'portable.txt').exists(),role==0)
                a,b=plans(copies,ports)
                self.assertEqual(plans(copies,ports),(a,b)) # cohort repeats after locking
                self.assertIn('-portable',a.argv);self.assertIn('-datapath',b.argv)
                self.assertEqual(a.data_root,a.profile);self.assertEqual(b.data_root,b.profile/'PCSX2x6')
                for path,original in snapshots.items():self.assertEqual(path.read_bytes(),original)

    def test_wrong_role_fails_before_copy(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp);exe,manifest,_=self.fixture(base,0);dest=base/'copy';dest.mkdir()
            with self.assertRaisesRegex(RuntimeError,'PCB2'):prepare(dest,exe,manifest,1,28012)
            self.assertEqual(list(dest.iterdir()),[])

    def test_ambiguous_root(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp);exe,_,_=self.fixture(base,0);(exe.parent/'PCSX2x6/inis').mkdir(parents=True);(exe.parent/'PCSX2x6/inis/PCSX2.ini').touch()
            with self.assertRaisesRegex(RuntimeError,'one flat or nested'):data_root(exe.parent)

    def test_source_cannot_be_normalized_in_place(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp);exe,_,originals=self.fixture(base,0,variant='absolute')
            with self.assertRaisesRegex(ValueError,'independent'):relocate_profile_ini(exe.parent,exe.parent)
            for path,original in originals.items():self.assertEqual(path.read_bytes(),original)

    def test_external_bios_filename_and_sidecars(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp);exe,manifest,_=self.fixture(base,0,variant='external');data=exe.parent
            custom=base/'custom';custom.mkdir();(custom/'selected.bin').write_bytes(b'custom-bios');(custom/'selected.mec').write_bytes(b'custom-mec')
            path=data/'inis/PCSX2.ini';path.write_text(path.read_text().replace('BIOS=system256.8g','BIOS='+str(custom/'selected.bin')))
            before=path.read_bytes();dest=base/'copy';dest.mkdir();_,_,private,*_=prepare(dest,exe,manifest,0,28011)
            cfg=validate_ini(private,private/'inis/PCSX2.ini');bios=private/cfg['Folders']['Bios']
            self.assertEqual(cfg['Filenames']['BIOS'],'selected.bin')
            self.assertEqual((bios/'selected.bin').read_bytes(),b'custom-bios');self.assertEqual((bios/'selected.mec').read_bytes(),b'custom-mec')
            self.assertEqual(path.read_bytes(),before)
