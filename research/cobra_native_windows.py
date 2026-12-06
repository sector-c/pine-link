"""Opt-in, disposable Windows Cobra native-socket trial; not normal hub support."""
import argparse
from contextlib import contextmanager
import ctypes
import hashlib
import json
from pathlib import Path
import struct
import sys
import time
import uuid

from arcade_profiles import EX, JP
from research.cobra_runtime_trial import OwnedCabinet, run, SHIM, require
from platforms.windows_cohort import QualificationCohort, CobraQualificationBackend
from platforms.windows_launch import LaunchPlan, identify_emulator, _local_path
from platforms.windows_paths import checked_relative, local_directory, overlap, scan_tree
from platforms.windows_profile import create_private_directory
from platforms.windows_profiles import _copy_tree, _copy_file, _PRIVATE_ENV, validate_ini, validate_arcade


def compiled(profile):
    path=Path(__file__).with_name('cobra_handoff_retained_'+('ex' if profile is EX else 'jp')+'.hex')
    raw=bytes.fromhex(path.read_text(encoding='ascii'))
    require(len(raw)==460 and hashlib.sha256(raw).hexdigest()==SHIM[profile.id],'compiled handoff hash mismatch')
    return raw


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
    basedir,dongle,sram=game_assets(source if source in manifest.parents else manifest.parent,source_data,manifest,role)
    _copy_tree(source,root)
    if source in manifest.parents:target=root/manifest.relative_to(source)
    else:
        game_root=root/'pinelink-cobra-game';game_root.mkdir();target=game_root/manifest.name
        _copy_file(manifest,target,manifest.stat());dest=game_root/basedir.name;dest.mkdir();_copy_tree(basedir,dest)
    data=data_root(root);_,copy_dongle,copy_sram=game_assets(root,data,target,role)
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
        root=local_directory(exe.parent);scan_tree(root,ignore_root_lock=True)
        require(data_root(root)==data,'copied data root changed')
        game_assets(root,data,manifest,role)
        cfg=validate_ini(data,data/'inis/PCSX2.ini')
        require(cfg.getboolean('UI','StartPaused') and cfg.getboolean('EmuCore','EnablePINE') and cfg.getint('EmuCore','PINESlot')==port and not cfg.getboolean('EmuCore','SaveStateOnShutdown') and cfg.get('Hotkeys','TogglePause')=='Keyboard/Space','copied startup settings changed')
        for rel,directory,_ in scan_tree(root,ignore_root_lock=True):
            path=root/rel
            if not directory and data in path.parents and path.suffix.casefold()=='.ini' and path.relative_to(data).parts[0].casefold() in {'inis','gamesettings'}:validate_ini(data,path)
        opts=('-portable',) if data==root else ('-datapath',str(root))
        result.append(LaunchPlan((str(exe),*opts,'-batch','-nofullscreen','--',str(manifest)),root,port,data))
    require(len(result)==2 and len(set(ports))==2 and not overlap(result[0].profile,result[1].profile),'distinct cabinet plans required')
    return tuple(result)


class WindowKeys:
    """Post normal pause hotkey only to the unique owned Cobra top-level window."""
    def __init__(self,cohort):self.cohort=cohort
    def toggle(self,process):
        from ctypes import wintypes as w
        u=ctypes.WinDLL('user32',use_last_error=True);callback=ctypes.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
        for name,args,rest in [('EnumWindows',[callback,w.LPARAM],w.BOOL),('GetWindowThreadProcessId',[w.HWND,ctypes.POINTER(w.DWORD)],w.DWORD),('IsWindowVisible',[w.HWND],w.BOOL),('GetWindowTextW',[w.HWND,w.LPWSTR,ctypes.c_int],ctypes.c_int),('MapVirtualKeyW',[w.UINT,w.UINT],w.UINT),('PostMessageW',[w.HWND,w.UINT,w.WPARAM,w.LPARAM],w.BOOL)]:
            fn=getattr(u,name);fn.argtypes=args;fn.restype=rest
        def owns(hwnd):
            pid=w.DWORD();return self.cohort.validates_cabinet(str(process.port),process) and u.GetWindowThreadProcessId(hwnd,ctypes.byref(pid)) and pid.value==process.pid
        deadline=time.monotonic()+3
        while True:
            windows=[]
            @callback
            def visit(hwnd,_):
                if u.IsWindowVisible(hwnd) and owns(hwnd):
                    title=ctypes.create_unicode_buffer(512);u.GetWindowTextW(hwnd,title,len(title))
                    if 'cobra' in title.value.casefold():windows.append(hwnd)
                return True
            require(u.EnumWindows(visit,0) and len(windows)<=1,'ambiguous owned Cobra window')
            if windows:break
            require(time.monotonic()<deadline,'owned Cobra window not found');time.sleep(.05)
        hwnd=windows[0];scan=u.MapVirtualKeyW(0x20,0);require(scan and owns(hwnd),'window ownership changed')
        lparam=1|(scan<<16);require(u.PostMessageW(hwnd,0x100,0x20,lparam),'pause press failed');time.sleep(.035)
        require(owns(hwnd) and u.PostMessageW(hwnd,0x101,0x20,lparam|0xc0000000),'pause release failed')


@contextmanager
def timer_period():
    winmm=ctypes.WinDLL('winmm');require(winmm.timeBeginPeriod(1)==0,'1 ms timer unavailable')
    try:yield
    finally:winmm.timeEndPeriod(1)


def interactive():
    settings=Path(__file__).resolve().parents[1]/'beta-tests/local-paths.json'
    defaults=json.loads(settings.read_text(encoding='utf-8')) if settings.is_file() else {}
    rev=input('Cobra revision EX or JP [EX]: ').strip().upper() or 'EX';require(rev in ('EX','JP'),'revision')
    def choose(key,label):
        default=defaults.get(key,'')
        value=input(f'{label} [{default}]: ').strip().strip('"') or default
        require(value and Path(value).is_file(),'existing file required');return value
    exes=[choose(f'arcade.exe{i}',f'PCB{i} portable emulator EXE') for i in (1,2)]
    games=[choose(f'COBRA_{rev}.pcb{i}',f'PCB{i} .acgame (native role already configured)') for i in (1,2)]
    parent=Path.home()/'PiNE.LINK-Cobra-native-runs';parent.mkdir(exist_ok=True);out=parent/uuid.uuid4().hex
    print('Fresh copied cabinets, several GB required:',out)
    print('Close all emulators, Start.cmd and other PINE clients. Do not use pause/reset/load-state controls.')
    print('Two readers and print capture enabled; selected saved cards use the normal per-revision inventory.')
    require(input('Type YES to run experimental disposable pair: ')=='YES','not confirmed')
    return ['--exes',*exes,'--games',*games,'--revision',rev,'--output',str(out),'--confirm-disposable']


def main(argv=None):
    if sys.platform!='win32':raise RuntimeError('Windows only')
    if argv is None and len(sys.argv)==1:argv=interactive()
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--exes',nargs=2,type=Path,required=True);ap.add_argument('--games',nargs=2,type=Path,required=True)
    ap.add_argument('--revision',choices=('EX','JP'),required=True);ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--slots',nargs=2,type=int,default=[28011,28012]);ap.add_argument('--seconds',type=int,default=600)
    ap.add_argument('--reader-state-dir',type=Path)
    ap.add_argument('--reader-card',action='append',default=[],metavar='SLOT:CARD')
    ap.add_argument('--reader-font-source',choices=('auto','hardware','pack','fallback'))
    ap.add_argument('--no-readers',action='store_true',help='socket-only diagnostic; omit both card models')
    ap.add_argument('--confirm-disposable',action='store_true');args=ap.parse_args(argv)
    from hub.reader_paths import default_reader_state_dir, parse_reader_card_selections
    selections=parse_reader_card_selections(args.reader_card,(1,2))
    require(not args.no_readers or not (selections or args.reader_state_dir or args.reader_font_source),'reader options require readers')
    require(args.confirm_disposable and 1<=args.seconds<=1800 and len(set(args.slots))==2 and all(1<=p<=65535 for p in args.slots),'explicit disposable pair required')
    exes=[identify_emulator(p.absolute()) for p in args.exes];games=[_local_path(p.absolute()) for p in args.games];out=args.output.absolute()
    require(not overlap(exes[0].parent,exes[1].parent) and all(not overlap(out,p.parent) for p in (*exes,*games)),'independent templates and new output required')
    profile=EX if args.revision=='EX' else JP;shim=compiled(profile)
    out=create_private_directory(local_directory(out.parent),out.name);copies=[];clients=[];cohort=None
    with (out/'events.jsonl').open('x',encoding='utf-8',buffering=1) as log:
        def emit(row):
            line=json.dumps(row);log.write(line+'\n');print(line,flush=True)
        try:
            for i in (0,1):
                emit({'event':'preparing','role':i});root=create_private_directory(out,f'cabinet-{i+1}')
                copies.append(prepare(root,exes[i],games[i],i,args.slots[i]))
            pairs=[(e.parent,g) for e,g,*_ in copies]
            env={e.parent:{key:str(e.parent/name) for key,name in _PRIVATE_ENV.items()} for e,*_ in copies}
            cohort=QualificationCohort(exes[0],pairs,preflight=lambda *_:plans(copies,args.slots),instance_env=env);cohort.start()
            backend=CobraQualificationBackend(cohort,confirmed=True);keys=WindowKeys(cohort);cabs=[]
            from pine_sol import Pine
            for i,port in enumerate(args.slots):
                cohort.wait_ready(port,timeout=40);proc=cohort.cabinet_process(port);p=Pine(str(port),backend=backend);clients.append(p)
                deadline=time.monotonic()+20
                while True:
                    require(cohort.validates_cabinet(str(port),proc),'owned cabinet exited')
                    try:
                        ident,status=p.info()
                        if ident[0]==profile.serial and status==1:break
                    except (OSError,EOFError,RuntimeError):pass
                    require(time.monotonic()<deadline,'initial paused Cobra unavailable');time.sleep(.05)
                def owns(x=proc):require(cohort.validates_cabinet(str(x.port),x),'owned cabinet ended')
                cabs.append(OwnedCabinet(p,proc.pid,profile,i,owns,lambda x=proc:keys.toggle(x),cohort.close))
            readers=None
            if not args.no_readers:
                from research.cobra_native_readers import ReaderPair
                state=args.reader_state_dir or default_reader_state_dir()
                readers=ReaderPair(out,state,selections=selections,font_source=args.reader_font_source,emit=emit)
                emit({'event':'readers_enabled','state_dir':str(state.absolute()),'card_ui':f'python -m hub.card_gui --revision {args.revision.lower()} --slots 1 2 --reader-state-dir "{state.absolute()}"'})
            with timer_period():summary=run(cabs,shim,args.seconds,emit,readers=readers)
            (out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
        except BaseException as exc:
            emit({'event':'fault','type':type(exc).__name__,'detail':str(exc)});raise
        finally:
            errors=[]
            for p in clients:
                try:p.close()
                except Exception as exc:errors.append(str(exc))
            if cohort is not None:
                try:cohort.close()
                except Exception as exc:errors.append(str(exc))
            unchanged=all(hashlib.sha256(p.read_bytes()).hexdigest()==digest for c in copies for p,digest in c[3:])
            emit({'event':'source_dongle_and_sram_verified','unchanged':unchanged,'cleanup_errors':errors})
            require(unchanged and not errors,'source verification or disposal failed')


if __name__=='__main__':main()
