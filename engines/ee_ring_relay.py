"""Reusable two-node EE ring relay. All title-specific values come from Protocol."""
import hashlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor, FIRST_COMPLETED, wait
from pine_client import W


class RingRelay:
    def __init__(self, protocol):
        self.protocol = protocol
        self.memory = protocol.memory
        self.packet = protocol.packet
        self.node = protocol.node
        self.timing = protocol.timing
        self.size = self.packet['record_bytes']
        self.groups = self.packet['records_per_group']
        self.ring = self.packet['ring_entries']

    def check(self, p, running=True, signatures=True):
        identity, status = p.info()
        if identity != self.protocol.identity:
            raise RuntimeError('Game/revision changed')
        if running and status != 0:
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

    def restore(self, b):
        self.check(b,running=False)
        n = self.node
        value = b.read(n['address'])
        if value == n['original']: return
        if value != n['replacement']:
            raise RuntimeError('Unexpected node getter; will not overwrite')
        self.check(b,running=False,signatures=False)
        b.call(W(n['address'],n['original']))
        if b.read(n['address']) != n['original']:
            raise RuntimeError('Restore readback failed')
        print('Restored B node getter',flush=True)

    def relay(self, src, dst, end, label, stop):
        m = self.memory; t = self.timing
        n = 0; states = set(); digests = set(); last = 0; prev = None
        while time.monotonic() < end and not stop.is_set():
            if time.monotonic()-last > t['signature_check_seconds']:
                self.check(src); self.check(dst); last = time.monotonic()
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
                print(label,n,'dst readiness',state,'published_node',dst.read(m['published_node']),'source packet',digest[:16],flush=True); prev=state
            stop.wait(t['relay_delay_seconds'])
        return {'direction':label,'groups':n,'states':sorted(states),'distinct_group_sample':len(digests)}

    def run(self,a,b,shutdown,deadline):
        self.check(a); self.check(b)
        n = self.node; published = self.memory['published_node']
        if any(p.read(n['address']) != n['original'] for p in (a,b)):
            raise RuntimeError('Nonoriginal node getter; restart VM before attaching')
        if a.read(published) != n['primary_id']:
            raise RuntimeError('A has unexpected primary node ID')
        stop = threading.Event(); attempted = False
        try:
            self.check(b,signatures=False); attempted=True
            b.call(W(n['address'],n['replacement']))
            if b.read(n['address']) != n['replacement']: raise RuntimeError('Patch verification failed')
            until = min(deadline,time.monotonic()+self.timing['node_publish_timeout_seconds'])
            while time.monotonic()<until and not shutdown.is_set():
                if b.read(published)==n['secondary_id']: break
                shutdown.wait(.02)
            else:
                if shutdown.is_set() or time.monotonic()>=deadline: return
                raise RuntimeError('B did not publish requested node ID')
            print(f'ACTIVE: {self.protocol.title}; node IDs {n["primary_id"]}/{n["secondary_id"]}',flush=True)
            with ThreadPoolExecutor(2) as ex:
                fs=[ex.submit(self.relay,a,b,deadline,'A->B',stop),ex.submit(self.relay,b,a,deadline,'B->A',stop)]
                try:
                    while not shutdown.is_set() and time.monotonic()<deadline:
                        done,_=wait(fs,timeout=.2,return_when=FIRST_COMPLETED)
                        if done: break
                finally: stop.set()
                # Join both directions before attempting restoration, even on error.
                wait(fs)
                for f in fs: print('SESSION',f.result(),flush=True)
        finally:
            if attempted:
                try: self.restore(b)
                except Exception as e:
                    print('RESTORATION UNCONFIRMED:',e,'Restart B before using it again.',flush=True)
                    shutdown.set()
