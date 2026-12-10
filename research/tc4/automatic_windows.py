"""Opt-in Windows TC4 native-socket beta using fresh copies of portable cabinets.

No normal hub admission or attachment to existing emulator processes. Windows
window controls and effective portable data paths need live qualification.
"""
import argparse
from contextlib import contextmanager
import ctypes
import hashlib
import json
from pathlib import Path
import sys
import threading
import time
import uuid

from . import automatic_boot as auto, fileless_entry as entry
from platforms.windows_cohort import QualificationCohort, CohortWindowsBackend
from platforms.windows_launch import LaunchPlan, identify_emulator, _local_path
from platforms.windows_paths import checked_relative, local_directory, overlap, scan_tree
from platforms.windows_profile import create_private_directory
from research.cobra_native_in_place import InPlacePair, portable_data
from . import in_place
from platforms.windows_profiles import (_copy_tree, _copy_file, _PRIVATE_ENV,
                                        validate_ini, validate_arcade)

SHIM_SHA256 = '625d736b1952af584aaab3ee2e22a7988c1aa24f6a81ea447e5238ef064b60a2'


NONBLOCKING_SHA256 = '00d7709f09ded8d18a030de31738cddced189f88c5d8535e7883380d4df4bfc9'


def qualified_shim(completion=None):
    """Pinned shim for TC4_RPC_COMPLETION: poll (360 bytes) or nonblocking (536)."""
    from .stage_rpc_handoff import completion_mode
    mode = completion or completion_mode()
    entry.require(mode in ('poll', 'nonblocking'), 'Windows TC4 supports TC4_RPC_COMPLETION=poll or nonblocking')
    name, size, digest = (('rpc_handoff.hex', 360, SHIM_SHA256) if mode == 'poll' else
                          ('rpc_handoff_nonblocking.hex', 536, NONBLOCKING_SHA256))
    raw = bytes.fromhex(Path(__file__).with_name(name).read_text(encoding='ascii'))
    entry.require(len(raw)==size and hashlib.sha256(raw).hexdigest()==digest, 'unqualified shim build')
    if mode == 'nonblocking':
        from .live_rpc_handoff import fast_path
        fast_path()  # the pinned fast-path code must be present too
    return raw


@contextmanager
def timer_period():
    winmm=ctypes.WinDLL('winmm')
    entry.require(winmm.timeBeginPeriod(1)==0,'1 ms Windows timer request failed')
    try:
        yield
    finally:
        winmm.timeEndPeriod(1)


def configure(root, role, port):
    """Edit only the fresh flat portable profile, never the user's template."""
    path = root/'inis'/'PCSX2.ini'
    cfg = validate_ini(root, path)
    settings = {'UI': {'StartPaused': 'true', 'PauseOnFocusLoss': 'false'},
                'EmuCore': {'EnablePINE': 'true', 'PINESlot': str(port),
                            'SaveStateOnShutdown': 'false'},
                'Hotkeys': {'FrameAdvance': 'Keyboard/N', 'TogglePause': 'Keyboard/Space'},
                'JVS': {'LightgunLinkAs2P': 'true' if role else 'false'}}
    for section, values in settings.items():
        if not cfg.has_section(section): cfg.add_section(section)
        for key, value in values.items():
            for existing in tuple(cfg[section]):
                if existing.casefold() == key.casefold(): del cfg[section][existing]
            cfg[section][key] = value
    with path.open('w', encoding='utf-8', newline='') as handle:
        cfg.write(handle, space_around_delimiters=False)


def game_elf(root, manifest):
    cfg = validate_arcade(root, manifest)
    entry.require(cfg.get('game','gameid',fallback='').upper() == 'NM00032' and
                  cfg.get('game','platform',fallback='').lower() == 'super256',
                  'only NM00032 System Super 256 supported')
    subdir = cfg.get('data','subdir',fallback='')
    entry.require(bool(subdir), 'explicit game subdir required')
    data = checked_relative(manifest.parent, subdir, directory=True)
    elf = checked_relative(data, cfg.get('data','elf'))
    media = checked_relative(data, cfg.get('data','mediasrc'))
    entry.require(media.is_file() and media.stat().st_size > 0, 'missing HDD media')
    entry.inspect_elf(elf)
    return elf, data


def prepare(root, exe, game, role, port):
    """Copy a trusted inactive portable installation and its explicit game assets."""
    exe = identify_emulator(exe)
    source = exe.parent
    game = _local_path(game)
    entry.require(not overlap(source, root), 'run directory overlaps source cabinet')
    entry.require((source/'inis'/'PCSX2.ini').is_file() and
                  not (source/'PCSX2x6'/'inis'/'PCSX2.ini').exists(),
                  'flat portable inis/PCSX2.ini required; nested layout unqualified')
    source_elf, data = game_elf(game.parent, game)
    _copy_tree(source, root)
    if source in game.parents:
        target = root/game.relative_to(source)
    else:
        # Copy only the selected game's manifest and its explicit subdirectory.
        game_root = root/'pinelink-tc4-game'
        game_root.mkdir()
        target = game_root/game.name
        _copy_file(game, target, game.stat())
        target_data = game_root/data.name
        target_data.mkdir()
        _copy_tree(data, target_data)
    original, _ = game_elf(root, target)
    entry.require(original.read_bytes() == source_elf.read_bytes(), 'game copy differs')
    configure(root, role, port)
    for name in _PRIVATE_ENV.values(): (root/name).mkdir(exist_ok=True)
    return root/exe.name, target, original


def plans_for(copies, ports):
    plans = []
    for (exe, game, _), port in zip(copies, ports, strict=True):
        root = local_directory(exe.parent)
        scan_tree(root, ignore_root_lock=True)
        exe = identify_emulator(exe)
        game_elf(root, game)
        cfg = validate_ini(root, root/'inis'/'PCSX2.ini')
        entry.require(cfg.get('UI','StartPaused') == 'true' and
                      cfg.get('EmuCore','EnablePINE') == 'true' and
                      cfg.getint('EmuCore','PINESlot') == port and
                      cfg.get('EmuCore','SaveStateOnShutdown') == 'false' and
                      cfg.get('Hotkeys','FrameAdvance') == 'Keyboard/N' and
                      cfg.get('Hotkeys','TogglePause') == 'Keyboard/Space' and
                      cfg.get('JVS','LightgunLinkAs2P') == ('true' if plans else 'false'),
                      'copied startup configuration changed')
        for rel, directory, _ in scan_tree(root, ignore_root_lock=True):
            if not directory and rel.suffix.casefold()=='.ini' and rel.parts[0].casefold() in {'inis','gamesettings'}:
                validate_ini(root, root/rel)
        plans.append(LaunchPlan((str(exe),'-portable','-batch','-nofullscreen','--',str(game)),root,port,root))
    entry.require(len(plans)==2 and len(set(ports))==2 and not overlap(plans[0].profile,plans[1].profile),'distinct pair required')
    return tuple(plans)


class TC4QualificationBackend(CohortWindowsBackend):
    """Explicit owned TC4 beta only; never selected by the ordinary hub."""
    observation_only = False
    tc4_qualification_only = True

    def __init__(self, cohort, *, confirmed=False):
        entry.require(confirmed is True and cohort.state=='running' and
                      len(cohort.plans)==2 and all(p.data_root==p.profile for p in cohort.plans),
                      'explicit owned TC4 portable pair required')
        super().__init__(cohort, strict_discovery=True)


class WindowKeys:
    """Only post normal Qt hotkeys to the unique visible owned TC4 window.

    The coordinator still checks paused state after each request; a missed
    key is not retried past its bounded window search. No global keyboard input.
    """
    def __init__(self, cohort):
        self.cohort=cohort
        self.lock=threading.Lock()

    def key(self, process, vk):
        from ctypes import wintypes as w
        u=ctypes.WinDLL('user32',use_last_error=True)
        cb=ctypes.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
        signatures={'EnumWindows':([cb,w.LPARAM],w.BOOL),
                    'GetWindowThreadProcessId':([w.HWND,ctypes.POINTER(w.DWORD)],w.DWORD),
                    'IsWindowVisible':([w.HWND],w.BOOL),
                    'GetWindowTextW':([w.HWND,w.LPWSTR,ctypes.c_int],ctypes.c_int),
                    'MapVirtualKeyW':([w.UINT,w.UINT],w.UINT),
                    'PostMessageW':([w.HWND,w.UINT,w.WPARAM,w.LPARAM],w.BOOL)}
        for name,(args,ret) in signatures.items():
            fn=getattr(u,name);fn.argtypes=args;fn.restype=ret
        def owns(hwnd):
            pid=w.DWORD()
            return (self.cohort.validates_cabinet(str(process.port),process) and
                    u.GetWindowThreadProcessId(hwnd,ctypes.byref(pid)) and pid.value==process.pid)
        with self.lock:
            deadline=time.monotonic()+3
            while True:
                windows=[]
                @cb
                def visit(hwnd,_):
                    if u.IsWindowVisible(hwnd) and owns(hwnd):
                        text=ctypes.create_unicode_buffer(512)
                        u.GetWindowTextW(hwnd,text,len(text))
                        if 'time crisis 4' in text.value.casefold(): windows.append(hwnd)
                    return True
                entry.require(u.EnumWindows(visit,0),'window enumeration failed')
                entry.require(len(windows)<=1,'ambiguous owned TC4 windows')
                if windows:break
                entry.require(time.monotonic()<deadline,'owned TC4 render window not found')
                time.sleep(.05)
            hwnd=windows[0]
            scan=u.MapVirtualKeyW(vk,0)
            entry.require(scan and owns(hwnd),'owned hotkey target changed')
            lparam=1|(scan<<16)
            entry.require(u.PostMessageW(hwnd,0x100,vk,lparam),'hotkey press failed')
            time.sleep(.035)
            entry.require(owns(hwnd) and u.PostMessageW(hwnd,0x101,vk,lparam|0xc0000000),'hotkey release failed')


def interactive_args():
    saved=Path(__file__).resolve().parents[2]/'beta-tests'/'local-paths.json'
    defaults=json.loads(saved.read_text(encoding='utf-8')) if saved.is_file() else {}
    def choose(key,label):
        default=defaults.get(key,'')
        while True:
            value=input(f'{label} [{default}]: ').strip().strip('\"') or default
            if value and Path(value).is_file():return value
            print('Select an existing file.')
    print('TC4 native socket beta: close both emulators and all other PINE clients first.')
    exes=[choose(f'arcade.exe{i}',f'Player {i} portable PCSX2x6 EXE') for i in (1,2)]
    games=[choose(f'TC4_ARCADE.pcb{i}',f'Player {i} TC4 .acgame') for i in (1,2)]
    parent=Path.home()/'PiNE.LINK-TC4-runs'
    parent.mkdir(exist_ok=True)
    out=parent/uuid.uuid4().hex
    print(f'Fresh private cabinet copies and logs: {out}')
    print('This can require several GB of free disk space. Do not operate pause controls during startup.')
    entry.require(input('Type YES to run the experimental disposable pair: ')=='YES','not confirmed')
    return ['--exes',*exes,'--games',*games,'--output',str(out),'--confirm-disposable']


def main(argv=None):
    if argv is None and len(sys.argv)==1 and sys.platform=='win32':argv=interactive_args()
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--exes',nargs=2,type=Path,required=True)
    ap.add_argument('--games',nargs=2,type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True,help='new private directory under an existing trusted parent')
    ap.add_argument('--slots',nargs=2,type=int,default=[28011,28012])
    ap.add_argument('--seconds',type=int,default=1800)
    ap.add_argument('--linked-samples',type=int)
    mode=ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--confirm-disposable',action='store_true')
    mode.add_argument('--confirm-in-place',action='store_true',
                      help='use the existing cabinets and game files directly (startup INI override restored after)')
    args=ap.parse_args(argv)
    if sys.platform!='win32':ap.error('Windows only')
    entry.require((args.confirm_disposable or args.confirm_in_place) and 1<=args.seconds<=1800 and
                  len(set(args.slots))==2 and all(1<=p<=65535 for p in args.slots) and
                  (args.linked_samples is None or 1<=args.linked_samples<=300),
                  'explicit distinct disposable pair and bounded duration required')
    exes=[identify_emulator(x.absolute()) for x in args.exes]
    games=[_local_path(x.absolute()) for x in args.games]
    entry.require(not overlap(exes[0].parent,exes[1].parent),'independent portable templates required')
    out=args.output.absolute()
    entry.require(all(not overlap(out,p.parent) for p in (*exes,*games)), 'output overlaps source')
    # Verify both stock ELFs before copying or launching anything.
    if args.confirm_in_place:
        source_elves=[in_place.inspect_source(portable_data(e.parent),g,i)[1]['elf'] for i,(e,g) in enumerate(zip(exes,games))]
    else:
        source_elves=[game_elf(g.parent,g)[0] for g in games]
    original=entry.inspect_elf(source_elves[0]);entry.inspect_elf(source_elves[1])
    shim=qualified_shim()
    out=create_private_directory(local_directory(out.parent),out.name)
    copies=[];cohort=None;clients=[];direct=None
    lock=threading.Lock()
    with (out/'events.jsonl').open('x',encoding='utf-8',buffering=1) as log:
        def emit(s,**_):
            with lock: log.write(s+'\n');print(s,flush=True)
        try:
            if args.confirm_in_place:
                direct=InPlacePair(exes,games,args.slots,out,lambda row:emit(json.dumps(row)),
                                   inspect=in_place.inspect_source,startup=in_place.startup)
                pairs=[(e.parent,g) for e,g in zip(exes,games,strict=True)]
                cohort=QualificationCohort(exes[0],pairs,preflight=direct.preflight,
                                           check_profile=local_directory,launch=direct.launch)
                emit(json.dumps({'event':'launch_mode','mode':'in_place','source_assets_writable':True}))
            else:
                for i in range(2):
                    emit(json.dumps({'event':'preparing_cabinet','cabinet':i+1}))
                    root=create_private_directory(out,f'cabinet-{i+1}')
                    copies.append(prepare(root,exes[i],games[i],i,args.slots[i]))
                    emit(json.dumps({'event':'cabinet_prepared','cabinet':i+1}))
                pairs=[(e.parent,g) for e,g,_ in copies]
                environments={e.parent:{key:str(e.parent/name) for key,name in _PRIVATE_ENV.items()} for e,_,_ in copies}
                cohort=QualificationCohort(exes[0],pairs,preflight=lambda *_:plans_for(copies,args.slots),instance_env=environments)
            cohort.start()
            backend=TC4QualificationBackend(cohort,confirmed=True)
            keys=WindowKeys(cohort);cabinet=[]
            for port in args.slots:
                cohort.wait_ready(port,timeout=40)
                process=cohort.cabinet_process(port)
                p=entry.Pine(str(port),backend=backend);clients.append(p)
                deadline=time.monotonic()+20
                while True:
                    entry.require(process.poll() is None,'owned cabinet exited')
                    if p.info()==(entry.IDENTITY,1):break
                    entry.require(time.monotonic()<deadline,'initial paused TC4 unavailable')
                    time.sleep(.05)
                cabinet.append(auto.Cabinet(p,process.pid,lambda x=process:keys.key(x,0x4e),
                    lambda x=process:keys.key(x,0x20),cohort.close))
            emit(json.dumps({'event':'windows_owned_pair_ready','seconds':args.seconds}))
            with timer_period():
                summary=auto.run_pair(cabinet,original[entry.OFFSET:entry.OFFSET+entry.END-entry.ENTRY],shim,args.seconds,emit=emit,linked_samples=args.linked_samples)
            (out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
        finally:
            errors=[]
            for p in clients:
                try:p.close()
                except Exception as exc:errors.append(str(exc))
            if cohort is not None:
                try:cohort.close()
                except Exception as exc:errors.append(str(exc))
            if direct is not None and direct.touched:
                if cohort is not None and cohort.state=='closed':
                    try:direct.restore()
                    except Exception as exc:errors.append(str(exc))
                else:errors.append('owned job disposal unconfirmed; restore INI backups only after closing both emulators')
            unchanged=all(hashlib.sha256(p.read_bytes()).digest()==hashlib.sha256(original).digest() for p in source_elves+[e for _,_,e in copies])
            emit(json.dumps({'event':'original_verified','unchanged':unchanged,'cohort_closed':cohort is None or cohort.state=='closed','cleanup_errors':errors}))
            entry.require(unchanged and not errors,'original verification or disposal failed')


if __name__=='__main__':main()
