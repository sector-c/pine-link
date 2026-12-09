"""A/B driver: TC4 native LIBNET shim, poll vs blocking completion, on a
disposable Linux pair launched with a staged (shim-baked) ELF copy.

usage: tc4_ab.py MODE OUTDIR SECONDS   (run from the repository root)
"""
import json, os, secrets, shutil, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, os.getcwd())
from research.tc4 import stage_rpc_handoff as st, live_rpc_handoff as lr
from pine_sol import Pine

MODE, OUT, SECONDS = sys.argv[1], Path(sys.argv[2]), float(sys.argv[3])
ENV = Path('/tmp/tc4env'); U = ENV/'squashfs-root/usr'
OUT.mkdir(mode=0o700)
os.environ['TC4_RPC_COMPLETION'] = MODE
elf = OUT/'TC4LOAD'
if MODE == 'baseline':
    shutil.copyfile(ENV/'TC4LOAD', elf); info = {}
else:
    info = st.stage(ENV/'TC4LOAD', elf)
print(json.dumps(dict(event='staged', mode=MODE, **info)), flush=True)

procs = []
def launch(role):
    root = OUT/str(role); root.mkdir(mode=0o700)
    cfg = root/'PCSX2x6'; (cfg/'inis').mkdir(parents=True)
    ini = (ENV/'inis'/f'tc4_{role}.ini').read_text().replace('StartPaused = true', 'StartPaused = false')
    if os.environ.get('AB_SPEED'): ini += '\n[Framerate]\nNominalScalar = '+os.environ['AB_SPEED']+'\n'
    if os.environ.get('AB_RENDERER'): ini = ini.replace('Renderer = 13', 'Renderer = '+os.environ['AB_RENDERER'])
    (cfg/'inis/PCSX2.ini').write_text(ini)
    shutil.copytree(ENV/'bios', cfg/'bios'); (cfg/'memcards').mkdir()
    shutil.copyfile(ENV/'tc4/NM00032.ps2', cfg/'memcards/dongle.ps2')
    data = root/'game/NM00032'; data.mkdir(parents=True)
    (data/'TC4LOAD').symlink_to(elf); (data/'NM00032.chd').symlink_to(ENV/'tc4/media/NM00032.chd')
    shutil.copyfile(ENV/'tc4/NM00032.ps2', data/'dongle.ps2')
    man = root/'game/NM00032.acgame'
    man.write_text('[game]\nname=Time Crisis 4\ngameid=NM00032\nplatform=super256\n[data]\nsubdir=NM00032\nelf=TC4LOAD\ndongle=dongle.ps2\nmediasrc=NM00032.chd\nmedia=HDD\n')
    d = f':{195+role}'
    auth = root/'xauth'; auth.touch(mode=0o600)
    subprocess.run(['xauth', '-f', str(auth), 'add', d, '.', secrets.token_hex(16)], check=True)
    x = subprocess.Popen(['Xvfb', d, '-screen', '0', '1280x900x24', '-nolisten', 'tcp', '-auth', str(auth)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    procs.append(x); time.sleep(.5)
    env = dict(os.environ, DISPLAY=d, XAUTHORITY=str(auth), HOME=str(root), XDG_DATA_HOME=str(root),
               XDG_CONFIG_HOME=str(root), XDG_RUNTIME_DIR=str(root), TMPDIR=str(root),
               LD_LIBRARY_PATH=str(U/'lib'), QT_PLUGIN_PATH=str(U/'plugins'), QT_QPA_PLATFORM='xcb',
               SDL_AUDIODRIVER='dummy', LIBGL_ALWAYS_SOFTWARE='1')
    p = subprocess.Popen([str(U/'bin/pcsx2-qt'), '-batch', str(man)], env=env, cwd=root,
                         stdout=(root/'emulator.log').open('w'), stderr=subprocess.STDOUT)
    procs.append(p)
    return root, p, d, auth

import threading
def shots(cabs, stop):
    n = 0
    while not stop.wait(15):
        n += 1
        for (root, _, d, auth), name in zip(cabs, ('pcb1', 'pcb2')):
            subprocess.run(f'xwd -root -display {d} -silent | convert xwd:- -crop 420x22+600+644 {OUT}/{name}-bar-{n:02d}.png', shell=True,
                           env=dict(os.environ, XAUTHORITY=str(auth)), timeout=30)
stop = threading.Event()
try:
    cabs = [launch(0), launch(1)]
    threading.Thread(target=shots, args=(cabs, stop), daemon=True).start()
    slots = (28161, 28162)
    eps = [str(r/f'pcsx2.sock.{s}') for (r, *_), s in zip(cabs, slots)]
    deadline = time.monotonic()+30
    while not all(os.path.exists(e) for e in eps):
        assert time.monotonic() < deadline, 'PINE sockets missing'; time.sleep(.05)
    if MODE == 'baseline':
        clients = [Pine(e) for e in eps]; t0 = time.monotonic(); samples = []
        hammer = bool(os.environ.get('AB_HAMMER')); passes = 0
        while time.monotonic()-t0 < SECONDS:
            if hammer and time.monotonic()-t0 > 10:
                until = time.monotonic()+1
                while time.monotonic() < until:
                    for c in clients:
                        try:
                            for ctx, _ in lr.CONTEXTS.values(): c.words(range(ctx+lr.MB_OFFSET, ctx+lr.MB_OFFSET+28, 4))
                            c.words((lr.FLAGS, lr.SOCKET, lr.ERROR, lr.FRAME)); c.block(st.ENTRY, 360)
                        except RuntimeError: pass
                    passes += 1; time.sleep(.0005)
            else: time.sleep(1)
            try: fr = [c.read(lr.FRAME) for c in clients]
            except Exception: fr = [None, None]
            samples.append(dict(seconds=round(time.monotonic()-t0, 3), frame=fr)); print(json.dumps(samples[-1]), flush=True)
        print(json.dumps(dict(event='hammer', passes=passes)), flush=True)
        (OUT/'summary.json').write_text(json.dumps(dict(samples=samples))); raise SystemExit(0)
    shim = st.shim_bytes(); clients = [Pine(e) for e in eps]
    deadline = time.monotonic()+30
    while True:
        try: ready = all(c.info() == (('nm00032', '00000000', ''), 0) and c.block(st.ENTRY, len(shim)) == shim for c in clients)
        except (OSError, EOFError, RuntimeError, ValueError): ready = False
        if ready: break
        assert time.monotonic() < deadline, 'staged image did not load'; time.sleep(.02)
    print(json.dumps(dict(event='loaded', shim_bytes=len(shim))), flush=True)
    peers = [lr.Peer(c, p.pid, shim) for c, (_, p, _, _) in zip(clients, cabs)]
    for peer in peers:
        for ctx, _ in lr.CONTEXTS.values():
            seq, ack = peer.p.words((ctx+lr.MB_OFFSET, ctx+lr.MB_OFFSET+4))
            assert ack == 0 and seq in (0, 1), 'not fresh'
    import collections
    import struct
    T = collections.defaultdict(list); first = {}; lastdone = {}; PK = []; FR = []
    orig = lr.Service.response
    def timed(self, i, lane, seq, op, data, recv):
        now = time.monotonic(); key = (i, lane)
        if first.get(key, (None,))[0] != seq:
            if key in lastdone: T[f'{lane}_gap_after_ack'].append(now - lastdone[key])
            first[key] = (seq, now)
        if lane == 'tx' and op == 14 and os.environ.get('AB_PKTLOG') and first.get(key, (None,))[0] == seq and ('pk', i, seq) not in first:
            first[('pk', i, seq)] = 1
            raw = data[36:]
            PK.append((now, i, struct.unpack_from('<I', raw, 4)[0], struct.unpack_from('<I', raw, 8)[0], struct.unpack_from('<I', raw, 12)[0], struct.unpack_from('<I', raw, 0x18)[0], struct.unpack_from('<I', raw, 0)[0]))
        rxto = float(os.environ.get('AB_RX_TIMEOUT_MS', '0'))/1000
        if lane == 'rx' and op == 13 and rxto and self.pending[i] is not None and self.pending[i][0] == seq and time.monotonic() - first[key][1] >= rxto:
            pv = self.provider; cab = pv.cabinets[i]; idx = pv._require(cab)
            if not pv._queues[idx]:
                pv._pending[idx] = None; self.pending[i] = None
                T['rx_timeouts'].append(0); lastdone[key] = time.monotonic()
                return lr.pack(-500, 0) + lr.ADDR[1-i] + lr.pack(lr.PORT)
        delay = float(os.environ.get('AB_TX_DELAY_MS', '0'))/1000
        if lane == 'tx' and op == 14 and delay and time.monotonic() - first[key][1] < delay: return None
        r = orig(self, i, lane, seq, op, data, recv)
        if r is not None:
            done = time.monotonic(); T[f'{lane}_{op}_host'].append(done - first[key][1]); lastdone[key] = done
        return r
    lr.Service.response = timed
    otick = lr.Peer.tick
    def ttick(self, i, service):
        t = time.monotonic(); r = otick(self, i, service); T[f'tick_pcb{i+1}'].append(time.monotonic()-t)
        if i == 0:
            if 'last_pass' in first: T['pass_period'].append(t-first['last_pass'])
            first['last_pass'] = t
        return r
    lr.Peer.tick = ttick
    TL = []
    def ttick2(self, i, service):
        r = ttick(self, i, service)
        if os.environ.get('AB_SAVESTATE') and not first.get(('ss', i)) and time.monotonic()-first.setdefault('t0', time.monotonic()) > float(os.environ['AB_SAVESTATE']):
            first[('ss', i)] = True
            try: self.p.call(b'\x09\x01'); print(json.dumps(dict(event='savestate', cabinet=i)), flush=True)
            except Exception as e: print(json.dumps(dict(event='savestate_failed', cabinet=i, error=str(e))), flush=True)
        if os.environ.get('AB_PKTLOG'):
            FR.append((time.monotonic(), i, self.p.read(lr.FRAME)))
        if i == 0 and os.environ.get('AB_TIMELINE'):
            p = self.p
            row = p.words([lr.FRAME] + [ctx+lr.MB_OFFSET+o for ctx, _ in lr.CONTEXTS.values() for o in (0, 4, 8)])
            depth = []
            for head in (0xC20FDC, 0xC20FEC, 0xC20FD0, 0xC20FE4):
                n = 0; node = p.read(head)
                while node and n < 61:
                    n += 1; node = p.read(node+0x444)
                depth.append(n)
            TL.append((time.monotonic(),) + row + tuple(depth))
        return r
    lr.Peer.tick = ttick2
    summary = lr.run(peers, SECONDS)
    if PK: (OUT/'packets.json').write_text(json.dumps(dict(packets=PK, frames=FR)))
    if TL: (OUT/'timeline.json').write_text(json.dumps(dict(lanes=list(lr.CONTEXTS), rows=TL)))
    def pct(v, q): v = sorted(v); return round(1000*v[min(len(v)-1, int(q*len(v)))], 2)
    summary['timing_ms'] = {k: dict(n=len(v), mean=round(1000*sum(v)/len(v), 2), p50=pct(v, .5), p90=pct(v, .9), max=pct(v, 1)) for k, v in T.items() if v}
    print(json.dumps(summary['timing_ms']), flush=True)
    (OUT/'summary.json').write_text(json.dumps(summary))
    for (root, _, d, auth), name in zip(cabs, ('pcb1', 'pcb2')):
        subprocess.run(f'xwd -root -display {d} -silent | convert xwd:- {OUT}/{name}.png', shell=True,
                       env=dict(os.environ, XAUTHORITY=str(auth)), timeout=30)
finally:
    stop.set()
    for p in reversed(procs):
        if p.poll() is None:
            p.terminate()
            try: p.wait(5)
            except subprocess.TimeoutExpired: p.kill()
    print(json.dumps(dict(event='disposed')), flush=True)
