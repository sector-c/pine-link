"""Reusable two-node EE ring relay. All title-specific values come from Protocol."""
import hashlib
import os
import queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor, FIRST_COMPLETED, wait
from pine_sol import W
from engines.node_binding import NodeSession


def hold_seconds():
    """Opt-in hold budget for simultaneous pauses/freezes (0 = off, the default).

    PINE_LINK_HOLD_SECONDS=N keeps the node patch on and stops writes while a
    VM reports PINE status 1 (paused) or its socket times out (frozen), then
    re-verifies identity, signatures and node binding before relaying again.
    Linux evidence: linked TC2/TC3 combat survived both VMs paused 5-30 s and
    both frozen 5 s. A one-sided stall over about 0.3 s still ends the match
    natively; hold cannot prevent that. The older experimental name
    PINE_LINK_EXPERIMENTAL_HOLD_SECONDS is accepted too.
    """
    for key in ('PINE_LINK_HOLD_SECONDS', 'PINE_LINK_EXPERIMENTAL_HOLD_SECONDS'):
        raw = os.environ.get(key, '').strip()
        if raw:
            try:
                return max(0.0, min(120.0, float(raw)))
            except ValueError:
                return 0.0
    return 0.0


class Held(Exception):
    """A recoverable stall: paused VM or transport timeout."""


class _Log:
    """Console output off the relay threads.

    A blocked console (for example a QuickEdit selection on Windows) must not
    stall a relay thread past the game's ~0.3 s link watchdog.
    """
    def __init__(self):
        self.queue = queue.SimpleQueue()
        self.thread = None
        self.lock = threading.Lock()

    def __call__(self, *args):
        with self.lock:
            if self.thread is None or not self.thread.is_alive():
                self.thread = threading.Thread(target=self._drain, name='ring-relay-log', daemon=True)
                self.thread.start()
        self.queue.put(args)

    def _drain(self):
        while True:
            args = self.queue.get()
            try:
                print(*args, flush=True)
            except (OSError, ValueError):
                pass


log = _Log()


class SharedVerifier:
    """One periodic full verify per session, shared by both relay directions.

    Previously each direction verified both clients every interval, doubling
    the work and making the two threads contend for each client's PINE lock.
    The direction that finds the check due runs it; the other keeps relaying
    (its per-group identity/status check still runs) instead of waiting.
    """
    def __init__(self, verify, interval, clock=time.monotonic):
        self.verify, self.interval, self.clock = verify, interval, clock
        self.lock = threading.Lock()
        self.last = None
        self.count = 0

    def due(self):
        return self.last is None or self.clock() - self.last > self.interval

    def maybe_verify(self):
        if not self.due() or not self.lock.acquire(blocking=False):
            return
        try:
            if self.due():
                self.verify()
                self.count += 1
                self.last = self.clock()
        finally:
            self.lock.release()


class RingRelay:
    def __init__(self, protocol):
        self.protocol = protocol
        # None: nothing patched; 'confirmed' or 'unconfirmed' after a session.
        self.restoration = None
        self.hold = hold_seconds()
        self.memory = protocol.memory
        self.packet = protocol.packet
        self.timing = protocol.timing
        self.size = self.packet['record_bytes']
        self.groups = self.packet['records_per_group']
        self.ring = self.packet['ring_entries']

    def check(self, p, running=True, signatures=True):
        identity, status = p.info()
        if identity != self.protocol.identity:
            raise RuntimeError('Game/revision changed')
        if running and status != 0:
            if status == 1 and getattr(self, 'hold', 0) > 0:
                raise Held('VM paused')
            raise RuntimeError('VM not running')
        if signatures and any(p.read(a) != w for a,w in self.protocol.signatures):
            raise RuntimeError('Instruction signature mismatch')

    def valid(self, data):
        if len(data) != self.size * self.groups:
            return False
        cs = self.packet['checksum']
        for i, seq in enumerate(self.packet['sequence_values']):
            rec = data[i*self.size:(i+1)*self.size]
            if rec[self.packet['sequence_offset']] != seq or rec[cs['offset']] != (cs['seed']+sum(rec[cs['start']:cs['end_exclusive']])) % 256:
                return False
        return True

    @staticmethod
    def words(address, data):
        return b''.join(W(address+i, int.from_bytes(data[i:i+4], 'little')) for i in range(0,len(data),4))

    def ready(self, a, b):
        for p in (a,b): self.check(p)
        tx = self.memory['transmit_buffer']
        first = [p.block(tx,self.size*self.groups) for p in (a,b)]
        time.sleep(self.timing['activity_sample_seconds'])
        second = [p.block(tx,self.size*self.groups) for p in (a,b)]
        return all(self.valid(x) and self.valid(y) and x != y for x,y in zip(first,second))

    def relay(self, src, dst, end, label, stop, session=None, verifier=None):
        m = self.memory; t = self.timing
        n = 0; states = set(); digests = set(); prev = None
        if verifier is None:
            verifier = SharedVerifier(session.verify if session is not None
                                      else (lambda: (self.check(src), self.check(dst))),
                                      t['signature_check_seconds'])
        held_since = None; holds = 0
        while time.monotonic() < end and not stop.is_set():
          try:
            if held_since is not None:
                # Leaving a hold: full re-verification before any write.
                if session is not None: session.verify()
                else: self.check(src); self.check(dst)
                log(label, 'HOLD released after', round(time.monotonic()-held_since, 3), 's')
                held_since = None
            verifier.maybe_verify()
            if dst.read(m['queued_count']):
                stop.wait(t['idle_poll_seconds']); continue
            idx = dst.read(m['consumer_index'])
            if not 0 <= idx < self.ring: raise RuntimeError('Invalid ring index')
            data = src.block(m['transmit_buffer'],self.size*self.groups)
            if not self.valid(data):
                stop.wait(t['idle_poll_seconds']); continue
            if dst.read(m['queued_count']) or dst.read(m['consumer_index']) != idx: continue
            self.check(src,signatures=False); self.check(dst,signatures=False)
            if stop.is_set(): break
            cmds = b''.join(self.words(m['receive_ring']+((idx+i)%self.ring)*self.size,data[i*self.size:(i+1)*self.size]) for i in range(self.groups))
            dst.call(cmds+W(m['producer_index'],(idx+self.groups)%self.ring)+W(m['queued_count'],self.groups)); n += 1
            digest = hashlib.sha256(data).hexdigest()
            if len(digests)<100000: digests.add(digest)
            state = dst.read(m['readiness_state']); states.add(state)
            if state != prev or n%100 == 0:
                log(label,n,'dst readiness',state,'published_node',dst.read(m['published_node']),'source packet',digest[:16]); prev=state
            stop.wait(t['relay_delay_seconds'])
          except (Held, TimeoutError) as exc:
            if self.hold <= 0:
                raise
            # No write is retried: the next pass re-reads queue and indices.
            if held_since is None:
                held_since = time.monotonic(); holds += 1
                log(label, 'HOLD start:', type(exc).__name__, exc)
            elif time.monotonic() - held_since > self.hold:
                raise RuntimeError(f'hold budget {self.hold:g}s exceeded: {exc}') from exc
            stop.wait(.05)
        return {'direction':label,'groups':n,'states':sorted(states),'distinct_group_sample':len(digests),'holds':holds}

    def run(self,a,b,shutdown,deadline):
        session = NodeSession(self.protocol, (a,b), self.check)
        stop = threading.Event()
        try:
            if not session.activate(shutdown, deadline): return
            print(f'ACTIVE: {self.protocol.title}; virtual nodes',
                  ', '.join(f'{n.endpoint}=0x{n.bus_address:04X}' for n in session.bus.nodes), flush=True)
            verifier = SharedVerifier(session.verify, self.timing['signature_check_seconds'])
            with ThreadPoolExecutor(2) as ex:
                fs=[ex.submit(self.relay,a,b,deadline,'A->B',stop,session,verifier),
                    ex.submit(self.relay,b,a,deadline,'B->A',stop,session,verifier)]
                try:
                    while not shutdown.is_set() and time.monotonic()<deadline:
                        done,_=wait(fs,timeout=.2,return_when=FIRST_COMPLETED)
                        if done: break
                finally: stop.set()
                # Join both directions before attempting restoration, even on error.
                wait(fs)
                for f in fs: print('SESSION',f.result(),flush=True)
        finally:
            patched = bool(session.attempted)
            try:
                session.close()
                if patched:
                    self.restoration = 'confirmed'
                for endpoint in session.vanished:
                    print('EMULATOR CLOSED:', endpoint, '- its node patch ended with the process; nothing to restore.', flush=True)
            except Exception as e:
                self.restoration = 'unconfirmed'
                print('RESTORATION UNCONFIRMED:',e,'Restart affected VMs before using them again.',flush=True)
                shutdown.set()
