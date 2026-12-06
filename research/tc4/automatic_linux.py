"""Explicit Linux research launcher for the automatic TC4 cold-start coordinator.

Requires two prepared PCSX2x6 INI templates (master, slave), original user
assets, an extracted PCSX2x6 usr tree, Xvfb, xauth and python-xlib. The launcher
copies only configuration and BIOS, creates fresh disposable cabinet profiles
and runs one bounded experiment. No debugger, game-file modifications, or
normal hub integration. No other PINE clients or GUI controls may be used.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import time
from . import automatic_boot as auto, fileless_entry as f


def stop(child):
    if child is not None and child.poll() is None:
        child.terminate()
        try:child.wait(3)
        except subprocess.TimeoutExpired:child.kill();child.wait(3)


class OwnedCabinet:
    def __init__(self, root, args, role):
        self.root=root;self.args=args;self.role=role
        self.x=self.p=self.client=self.display=None
        self.log=None

    def start(self):
        from Xlib import display
        root=self.root;args=self.args;role=self.role
        root.mkdir(mode=0o700)
        config=root/'PCSX2x6';(config/'inis').mkdir(parents=True)
        shutil.copyfile(args.inis[role],config/'inis/PCSX2.ini')
        shutil.copytree(args.bios,config/'bios')
        (config/'memcards').mkdir()
        shutil.copyfile(args.dongle,config/'memcards/dongle.ps2')
        game=root/'game';data=game/'NM00032';data.mkdir(parents=True)
        (data/'TC4LOAD').symlink_to(args.original)
        (data/'NM00032.chd').symlink_to(args.hdd)
        shutil.copyfile(args.dongle,data/'dongle.ps2')
        manifest=game/'NM00032.acgame'
        manifest.write_text('[game]\nname=Time Crisis 4\ngameid=NM00032\nplatform=super256\n[data]\nsubdir=NM00032\nelf=TC4LOAD\ndongle=dongle.ps2\nmediasrc=NM00032.chd\nmedia=HDD\n')
        d=f':{args.displays[role]}'
        authority=root/'xauth';authority.touch(mode=0o600)
        subprocess.run(['xauth','-f',str(authority),'add',d,'.',secrets.token_hex(16)],check=True)
        self.x=subprocess.Popen(['Xvfb',d,'-screen','0','1280x900x24','-nolisten','tcp','-auth',str(authority)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        env=dict(os.environ,DISPLAY=d,XAUTHORITY=str(authority),HOME=str(root),XDG_DATA_HOME=str(root),XDG_CONFIG_HOME=str(root),XDG_RUNTIME_DIR=str(root),TMPDIR=str(root),LD_LIBRARY_PATH=str(args.usr/'lib'),QT_PLUGIN_PATH=str(args.usr/'plugins'),QT_QPA_PLATFORM='xcb',SDL_AUDIODRIVER='dummy',LIBGL_ALWAYS_SOFTWARE='1')
        # Xlib also needs the private display cookie; use explicit auth below.
        # Readiness is bounded, and failure never falls back to another display.
        # Python-xlib uses XAUTHORITY from the environment. Open sequentially
        # before any coordinator threads exist, and restore it immediately.
        old=os.environ.get('XAUTHORITY');os.environ['XAUTHORITY']=str(authority)
        try:
            deadline=time.monotonic()+5
            while True:
                f.require(self.x.poll() is None,'private display exited')
                try:self.display=display.Display(d);break
                except Exception:
                    f.require(time.monotonic()<deadline,'private display unavailable');time.sleep(.05)
        finally:
            if old is None:os.environ.pop('XAUTHORITY',None)
            else:os.environ['XAUTHORITY']=old
        self.log=(root/'emulator.log').open('w')
        self.p=subprocess.Popen([str(args.usr/'bin/pcsx2-qt'),'-batch',str(manifest)],env=env,cwd=root,stdout=self.log,stderr=subprocess.STDOUT)
        endpoint=root/f'pcsx2.sock.{args.slots[role]}'
        deadline=time.monotonic()+20
        while True:
            f.require(self.p.poll() is None,'emulator exited during boot')
            try:
                if self.client is None:self.client=f.Pine(f.private_endpoint(str(endpoint)))
                if self.client.info()==(f.IDENTITY,1):break
            except (OSError,EOFError,RuntimeError,ValueError):pass
            f.require(time.monotonic()<deadline,'initial paused TC4 unavailable');time.sleep(.05)
        f.require(self.client.connection_snapshot()[1]==self.p.pid,'unexpected socket owner')
        return auto.Cabinet(self.client,self.p.pid,lambda:self.key('n'),lambda:self.key('space'),self.dispose)

    def key(self,name):
        from Xlib import X,XK
        from Xlib.ext import xtest
        f.require(self.p.poll() is None and self.x.poll() is None,'owned emulator/display exited')
        d=self.display
        windows=[w for w in d.screen().root.query_tree().children if w.get_wm_name()=='Time Crisis 4']
        f.require(len(windows)==1,'expected one TC4 render window')
        windows[0].set_input_focus(X.RevertToParent,X.CurrentTime);d.sync()
        code=d.keysym_to_keycode(XK.string_to_keysym(name))
        f.require(code!=0,'missing key mapping')
        xtest.fake_input(d,X.KeyPress,code);d.sync();time.sleep(.035)
        xtest.fake_input(d,X.KeyRelease,code);d.sync()

    def dispose(self):
        errors=[]
        for name,action in (('client',lambda:self.client.close()),('p',lambda:stop(self.p)),
                            ('display',lambda:self.display.close()),('x',lambda:stop(self.x)),
                            ('log',lambda:self.log.close())):
            if getattr(self,name) is not None:
                try:action();setattr(self,name,None)
                except Exception as exc:errors.append(f'{name}: {exc}')
        if errors:raise RuntimeError('cabinet disposal: '+ '; '.join(errors))


def main():
    import configparser
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('usr','bios','original','hdd','dongle','output'):
        ap.add_argument('--'+name,type=lambda s:Path(s).resolve(),required=True)
    ap.add_argument('--inis',nargs=2,type=Path,required=True)
    ap.add_argument('--slots',nargs=2,type=int,required=True)
    ap.add_argument('--displays',nargs=2,type=int,required=True)
    ap.add_argument('--seconds',type=float,default=65)
    ap.add_argument('--linked-samples',type=int,help='end early after this many consecutive healthy linked samples')
    ap.add_argument('--confirm-disposable',action='store_true')
    args=ap.parse_args()
    f.require(args.confirm_disposable and 1<=args.seconds<=300 and len(set(args.slots))==len(set(args.displays))==2 and (args.linked_samples is None or 1<=args.linked_samples<=300),'explicit distinct disposable pair required')
    for i,path in enumerate(args.inis):
        ini=configparser.ConfigParser(interpolation=None,strict=False);ini.read(path)
        for section,key,value in [('UI','StartPaused','true'),('EmuCore','EnablePINE','true'),('EmuCore','PINESlot',str(args.slots[i])),('EmuCore','SaveStateOnShutdown','false'),('Hotkeys','FrameAdvance','Keyboard/N'),('Hotkeys','TogglePause','Keyboard/Space')]:
            f.require(ini.get(section,key,fallback='')==value,f'profile {i}: expected {section}/{key}={value}')
    original=f.inspect_elf(args.original);shim=f.shim_bytes()
    args.output.mkdir(mode=0o700)
    cabs=[OwnedCabinet(args.output/str(i),args,i) for i in range(2)]
    with (args.output/'events.jsonl').open('x',buffering=1) as log:
        import threading
        lock=threading.Lock()
        def emit(s,**kw):
            with lock:log.write(s+'\n');print(s,flush=True)
        try:
            pair=[c.start() for c in cabs]
            summary=auto.run_pair(pair,original[f.OFFSET:f.OFFSET+f.END-f.ENTRY],shim,args.seconds,emit=emit,linked_samples=args.linked_samples)
            (args.output/'summary.json').write_text(json.dumps(summary,indent=2))
        finally:
            errors=[]
            for c in cabs:
                try:c.dispose()
                except Exception as exc:errors.append(str(exc))
            emit(json.dumps(dict(event='original_verified',unchanged=hashlib.sha256(args.original.read_bytes()).digest()==hashlib.sha256(original).digest(),disposal_errors=errors)))
            if errors:raise RuntimeError('launcher disposal failed: '+ '; '.join(errors))

if __name__=='__main__':main()
