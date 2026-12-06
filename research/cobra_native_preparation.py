"""Prepare independent Cobra profiles and validate their exact launch plans.

No VM launch, original-profile edits, or native runtime handoff here.
"""
import hashlib
from pathlib import Path
import struct

from platforms.windows_launch import LaunchPlan
from platforms.windows_paths import checked_relative, local_directory, overlap, scan_tree
from platforms.windows_profiles import _copy_tree, _PRIVATE_ENV, validate_ini, validate_arcade
from research.cobra_native_source import inspect_source, copy_manifest, relocate_profile_ini


def require(ok, detail):
    if not ok:
        raise RuntimeError(detail)


def data_root(root):
    candidates=[p for p in (root,root/'PCSX2x6') if (p/'inis/PCSX2.ini').is_file()]
    require(len(candidates)==1,'one flat or nested portable data root required')
    return candidates[0]


def game_assets(root, data, manifest, role):
    cfg=validate_arcade(root,manifest)
    require(cfg.get('game','gameid',fallback='').upper()=='NM00021' and cfg.get('game','platform',fallback='')=='256','original NM00021 System 256 manifest required')
    basedir=checked_relative(manifest.parent,cfg.get('data','subdir'),directory=True)
    for key in ('elf','mediasrc'):
        asset=checked_relative(basedir,cfg.get('data',key));require(asset.is_file() and asset.stat().st_size>0,'missing game '+key)
    sram=checked_relative(basedir,cfg.get('data','sram',fallback='sram.bin'))
    raw=sram.read_bytes();require(len(raw)==32768,'32 KiB native SRAM required')
    require(all(struct.unpack_from('<I',raw,b+0x1354)[0]==0xaa55aa55 and struct.unpack_from('<I',raw,b+0x1bc)[0]==role for b in (0,0x1360)),f'prepare native PCB{role+1} SRAM before launch')
    ini=validate_ini(data,data/'inis/PCSX2.ini')
    cards=checked_relative(data,ini.get('Folders','MemoryCards',fallback='memcards'),directory=True)
    dongle=checked_relative(cards,cfg.get('data','dongle'))
    require(dongle.is_file() and dongle.stat().st_size>0,'missing original dongle in memcards')
    card=cfg.get('data','card',fallback='')
    if card:
        asset=checked_relative(cards,card)
        require(asset.is_file() and asset.stat().st_size>0,'missing optional save card')
    return basedir,dongle,sram


def configure(data,port):
    path=data/'inis/PCSX2.ini';cfg=validate_ini(data,path)
    for section,values in {'UI':{'StartPaused':'true','PauseOnFocusLoss':'false'},'EmuCore':{'EnablePINE':'true','PINESlot':str(port),'SaveStateOnShutdown':'false'},'Hotkeys':{'TogglePause':'Keyboard/Space'}}.items():
        if not cfg.has_section(section):cfg.add_section(section)
        for key,value in values.items():
            for existing in tuple(cfg[section]):
                if existing.casefold()==key.casefold():del cfg[section][existing]
            cfg[section][key]=value
    with path.open('w',encoding='utf-8',newline='') as f:cfg.write(f,space_around_delimiters=False)


def prepare(root,exe,manifest,role,port):
    source=exe.parent;source_data=data_root(source)
    require(not overlap(root,source) and not overlap(root,manifest.parent),'output overlaps source')
    cfg,assets=inspect_source(source_data,manifest,role)
    dongle,sram=assets['dongle'],assets['sram']
    _copy_tree(source,root)
    data=data_root(root)
    relocate_profile_ini(source_data,data)
    target=copy_manifest(root,data,cfg,assets)
    _,copy_dongle,copy_sram=game_assets(root,data,target,role)
    require(copy_dongle.read_bytes()==dongle.read_bytes() and copy_sram.read_bytes()==sram.read_bytes(),'private asset copy differs')
    configure(data,port)
    if data!=root:
        # Only remove copied markers, so -datapath selects the nested data root.
        for name in ('portable.txt','portable.ini'):
            if (root/name).is_file():(root/name).unlink()
    for name in _PRIVATE_ENV.values():(root/name).mkdir(exist_ok=True)
    return root/exe.name,target,data,(dongle,hashlib.sha256(dongle.read_bytes()).hexdigest()),(sram,hashlib.sha256(sram.read_bytes()).hexdigest())


def plans(copies,ports):
    result=[]
    for role,((exe,manifest,data,*_),port) in enumerate(zip(copies,ports,strict=True)):
        root=local_directory(exe.parent);entries=scan_tree(root,ignore_root_lock=True)
        require(data_root(root)==data,'copied data root changed')
        game_assets(root,data,manifest,role)
        cfg=validate_ini(data,data/'inis/PCSX2.ini')
        require(cfg.getboolean('UI','StartPaused') and cfg.getboolean('EmuCore','EnablePINE') and cfg.getint('EmuCore','PINESlot')==port and not cfg.getboolean('EmuCore','SaveStateOnShutdown') and cfg.get('Hotkeys','TogglePause')=='Keyboard/Space','copied startup settings changed')
        game_settings=checked_relative(data,cfg.get('Folders','GameSettings',fallback='gamesettings'),directory=True)
        for rel,directory,_ in entries:
            path=root/rel
            if not directory and path.suffix.casefold()=='.ini' and any(p in path.parents for p in (data/'inis',data/'gamesettings',game_settings)):
                validate_ini(data,path)
        opts=('-portable',) if data==root else ('-datapath',str(root))
        result.append(LaunchPlan((str(exe),*opts,'-batch','-nofullscreen','--',str(manifest)),root,port,data))
    require(len(result)==2 and len(set(ports))==2 and not overlap(result[0].profile,result[1].profile),'distinct cabinet plans required')
    return tuple(result)
