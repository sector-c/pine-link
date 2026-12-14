"""Opt-in Windows Cobra native-socket beta or isolated qualification trial."""
import argparse
from contextlib import contextmanager
import ctypes
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import uuid

from arcade_profiles import EX, JP
from research.cobra_runtime_trial import OwnedCabinet, run, SHIM, BLOCKING_SHIM, NONBLOCKING_SHIM, fast_path, require
from platforms.windows_cohort import QualificationCohort, CobraQualificationBackend
from platforms.windows_launch import identify_emulator, _local_path
from platforms.windows_paths import local_directory, overlap
from platforms.windows_profile import create_private_directory
from platforms.windows_profiles import _PRIVATE_ENV
from research.cobra_native_preparation import data_root, game_assets, configure, prepare, plans
from research.cobra_native_source import inspect_source
from research.cobra_native_in_place import InPlacePair


COMPLETIONS=('nonblocking','blocking','poll')


def completion_mode(environ=None):
    """Guest RPC completion.

    'nonblocking' (default): sends and buffered receives complete in the guest
    without waiting for the host, so the link runs at full frame rate.
    'blocking': every RPC waits once for the host ack (about half frame rate).
    'poll': the earlier build that loops on Cobra's timed sleep.
    Set PINE_COBRA_NATIVE_COMPLETION=blocking or poll for an A/B comparison."""
    mode=(os.environ if environ is None else environ).get('PINE_COBRA_NATIVE_COMPLETION','nonblocking').strip().lower()
    require(mode in COMPLETIONS,'PINE_COBRA_NATIVE_COMPLETION must be nonblocking, blocking or poll')
    return mode


def compiled(profile,completion='nonblocking'):
    require(completion in COMPLETIONS,'unknown completion mode')
    rev='ex' if profile is EX else 'jp'
    name,size,pins={'poll':('cobra_handoff_retained_',460,SHIM),
                    'blocking':('cobra_handoff_blocking_',512,BLOCKING_SHIM),
                    'nonblocking':('cobra_handoff_nonblocking_',520,NONBLOCKING_SHIM)}[completion]
    raw=bytes.fromhex(Path(__file__).with_name(name+rev+'.hex').read_text(encoding='ascii'))
    require(len(raw)==size and hashlib.sha256(raw).hexdigest()==pins[profile.id],'compiled handoff hash mismatch')
    if completion=='nonblocking':fast_path(profile)  # pinned fast-path code must be present too
    return raw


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
    rev=input('Cobra revision (EX/JP) [EX]: ').strip().upper() or 'EX'
    require(rev in ('EX','JP'),'Cobra revision must be EX or JP')
    def choose(label):
        while True:
            value=input(label+': ').strip().strip('"')
            path=Path(value).expanduser()
            if value and path.is_file():return str(path.resolve())
            print('Select an existing file.')
    exes=[choose(f'Player {i} portable PCSX2x6 EXE') for i in (1,2)]
    games=[choose(f'Player {i} Cobra .acgame') for i in (1,2)]
    pairs=list(zip(exes,games))
    for i,(exe,game) in enumerate(pairs,1):
        print(f'PCB{i}: {exe} | {game}')
    parent=Path.home()/'PiNE.LINK-Cobra-native-runs';parent.mkdir(exist_ok=True);out=parent/uuid.uuid4().hex
    print('Fresh copied cabinets, several GB required:',out)
    print('Close all emulators, Start.cmd and other PINE clients. Do not use pause/reset/load-state controls.')
    print('Link only by default; PCSX2x6 v0.3.0+ handles cards and printing.')
    require(input('Type YES to run experimental disposable pair: ')=='YES','not confirmed')
    return ['--exes',*exes,'--games',*games,'--revision',rev,'--output',str(out),'--confirm-disposable']


def main(argv=None):
    if sys.platform!='win32':raise RuntimeError('Windows only')
    if argv is None and len(sys.argv)==1:argv=interactive()
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--exes',nargs=2,type=Path,required=True);ap.add_argument('--games',nargs=2,type=Path,required=True)
    ap.add_argument('--revision',choices=('EX','JP'),required=True);ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--slots',nargs=2,type=int,default=[28011,28012]);ap.add_argument('--seconds',type=int)
    ap.add_argument('--reader-state-dir',type=Path)
    ap.add_argument('--reader-card',action='append',default=[],metavar='SLOT:CARD')
    ap.add_argument('--reader-font-source',choices=('auto','hardware','pack','fallback'))
    # Readers are off by default: PCSX2x6 v0.3.0+ has a built-in Cobra card reader.
    ap.add_argument('--readers',action='store_true',help='legacy: run PiNE.READER card readers (PCSX2x6 before v0.3.0 only)')
    ap.add_argument('--no-readers',action='store_true',help='link only, no PiNE.READER (the default; kept for old launchers)')
    mode=ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--confirm-disposable',action='store_true')
    mode.add_argument('--confirm-in-place',action='store_true');args=ap.parse_args(argv)
    if args.confirm_disposable and args.seconds is None:args.seconds=600
    from hub.reader_paths import default_reader_state_dir, parse_reader_card_selections
    selections=parse_reader_card_selections(args.reader_card,(1,2))
    require(not (args.readers and args.no_readers),'use --readers or --no-readers, not both')
    require(args.readers or not (selections or args.reader_state_dir or args.reader_font_source),'reader options require --readers')
    require((args.seconds is None or 1<=args.seconds<=1800) and len(set(args.slots))==2 and all(1<=p<=65535 for p in args.slots),'invalid pair slots or duration')
    exes=[identify_emulator(p.absolute()) for p in args.exes];games=[_local_path(p.absolute()) for p in args.games];out=args.output.absolute()
    require(not overlap(exes[0].parent,exes[1].parent) and all(not overlap(out,p.parent) for p in (*exes,*games)),'independent templates and new output required')
    profile=EX if args.revision=='EX' else JP;completion=completion_mode();shim=compiled(profile,completion)
    out=create_private_directory(local_directory(out.parent),out.name);copies=[];clients=[];cohort=None;direct=None
    with (out/'events.jsonl').open('x',encoding='utf-8',buffering=1) as log:
        def emit(row):
            line=json.dumps(row);log.write(line+'\n');print(line,flush=True)
        emit({'event':'rpc_completion','mode':completion})
        try:
            if args.confirm_in_place:
                direct=InPlacePair(exes,games,args.slots,out,emit)
                pairs=[(e.parent,g) for e,g in zip(exes,games,strict=True)]
                # Existing trusted local installs are not private qualification roots.
                # Preserve job ownership, locks and strict connected-peer evidence.
                cohort=QualificationCohort(exes[0],pairs,preflight=direct.preflight,
                                           check_profile=local_directory,launch=direct.launch)
                emit({'event':'launch_mode','mode':'in_place','source_assets_writable':True})
                cohort.start()
            else:
                for i in (0,1):
                    _, assets=inspect_source(data_root(exes[i].parent),games[i],i)
                    emit({'event':'source_assets_resolved','role':i,'assets':{k:str(v) for k,v in assets.items()}})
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
            if not args.readers:
                emit({'event':'readers_disabled','reason':'emulator_builtin_reader'})
            else:
                emit({'event':'legacy_readers','notice':'PiNE.READER is legacy: PCSX2x6 v0.3.0 and later read and print Cobra cards with their own built-in card reader. Use --readers only on older PCSX2x6, or set the emulator Card Reader setting to Disabled first, otherwise two readers answer the game.'})
                from research.cobra_native_readers import ReaderPair
                state=args.reader_state_dir or default_reader_state_dir()
                readers=ReaderPair(out,state,selections=selections,font_source=args.reader_font_source,emit=emit)
                emit({'event':'readers_enabled','state_dir':str(state.absolute()),'card_ui':f'python -m hub.card_gui --revision {args.revision.lower()} --slots 1 2 --reader-state-dir "{state.absolute()}"'})
            with timer_period():summary=run(cabs,shim,args.seconds,emit,readers=readers)
            (out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
        except KeyboardInterrupt:
            if not args.confirm_in_place:raise
            emit({'event':'stopped','reason':'user_interrupt'})
        except BaseException as exc:
            emit({'event':'fault','type':type(exc).__name__,'detail':str(exc)});raise
        finally:
            primary=sys.exc_info()[1]
            errors=[]
            for p in clients:
                try:p.close()
                except Exception as exc:errors.append(str(exc))
            if cohort is not None:
                try:cohort.close()
                except Exception as exc:errors.append(str(exc))
            if args.confirm_in_place:
                if direct is not None and direct.touched:
                    if cohort is not None and cohort.state=='closed':
                        try:direct.restore()
                        except Exception as exc:errors.append(str(exc))
                    else:errors.append('owned job disposal unconfirmed; restore INI backups only after closing both emulators')
                emit({'event':'in_place_cleanup','ini_restored':None if direct is None else not direct.touched,
                      'source_assets_writable':True,'cleanup_errors':errors})
                if errors:
                    message='in-place cleanup failed; see ini_backup events: '+'; '.join(errors)
                    if primary is None:raise RuntimeError(message)
                    # Keep the original runtime fault visible; cleanup is separately logged.
                    if hasattr(primary,'add_note'):primary.add_note(message)
            else:
                unchanged=(all(hashlib.sha256(p.read_bytes()).hexdigest()==digest for c in copies for p,digest in c[3:])
                           if copies else None)
                emit({'event':'source_dongle_and_sram_verified','unchanged':unchanged,'checked_cabinets':len(copies),'cleanup_errors':errors})
                require(unchanged is not False and not errors,'source verification or disposal failed')


if __name__=='__main__':main()
