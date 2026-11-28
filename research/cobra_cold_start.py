"""Opt-in stock Cobra cold-start experiment. Local disposable cabinets only.
No guest code patches, no save states, no VM control. Not production qualified.
"""
import hashlib
import struct
from arcade_profiles import EX, JP, identify, ee_address as A
from engines.system2x6_frame_relay import STOCK_SCHEDULERS, TX, RX, CTX, FLAGS
from pine_go import P, W
from virtual_nodes import endpoint_key

MIRROR = {EX.id: 0x59adcc, JP.id: 0x59afcc}
ROLE_ANCHOR = {EX.id: 0x25e2d4, JP.id: 0x25e454}
MIRROR_ANCHOR = {EX.id: 0x25d4b4, JP.id: 0x25d634}


def snapshot(p, profile):
    d = profile.data_delta
    offsets = [profile.selector-d, FLAGS, 0xc74190, 0xc741a4,
               0xc741b0, 0xc741b4, 0xc741b8, 0xc751c0, 0xc751c4,
               0xc751cc, 0xc75a00, 0xc741a8, 0xc741ac,
               0x4873fc, 0xc50fe4, 0x487400, 0xc50fc0,
               CTX, CTX+4, CTX+8, CTX+16, CTX+32, 0xc751c8, TX, TX+4, RX, MIRROR[profile.id]-d, CTX+16]
    names = ('role','flags','local_port','peer_port','worker1','worker2','worker3',
             'tx','rx','rx_len','rx_alt','init_semaphore','receiver_thread',
             'bound','rpc_server','rpc_sem','rpc_packet','mode','state','command','counter',
             'tx_cursor','length','header','mode_header','rx_header','mirror','end_counter')
    r = dict(zip(names, struct.unpack('<28I', p.call(b''.join(P(A(o+d)) for o in offsets)))))
    r['counter'] &= 65535; r['end_counter'] &= 65535
    return r


def ownership(r, profile, role):
    d = profile.data_delta
    return (r['role'] == role and not (r['local_port'] & 65535 or r['peer_port'] & 65535)
            and all(r[k] == 0xffffffff for k in ('worker1','worker2','worker3'))
            and r['tx'] == TX+d and r['rx'] == RX+d and not (r['rx_len'] or r['rx_alt']))


def ready(r, profile, role):
    """Original mode-2 idle source after RPC setup has stopped; no writes."""
    d = profile.data_delta
    return (ownership(r, profile, role) and r['flags'] in ((1,) if role == 0 else (1,9))
            and r['mirror'] == 0 and r['receiver_thread'] != 0 and r['init_semaphore'] != 0
            and r['bound'] == 1 and r['rpc_server'] != 0 and r['rpc_sem'] == 0xffffffff and r['rpc_packet'] == 0
            and r['mode'] == 2 and r['state'] in (0x200,0x201,0x202) and r['command'] == 0
            and r['counter'] == r['end_counter'] and r['counter'] >= 64
            and r['length'] == 55 and r['tx_cursor'] == TX+d+55
            and r['header'] & 65535 == int.from_bytes(profile.packet_header,'little')
            and int.from_bytes(r['header'].to_bytes(4,'little')[2:],'big') == (r['counter']+1)&65535
            and r['mode_header'] & 255 == 2 and r['rx_header'] & 65535 == 0)


class ColdStart:
    def __init__(self, clients, profile):
        if profile is not JP and profile is not EX: raise ValueError('built-in Cobra profile required')
        self.clients = tuple(clients); self.profile = profile; self.used = False
        if len(self.clients) != 2 or len({endpoint_key(p.endpoint) for p in self.clients}) != 2:
            raise ValueError('two distinct local endpoints required')

    def fingerprints(self):
        ids=[]
        for p in self.clients:
            meta=p.info()
            if meta[1]!=0 or identify(p,meta) is not self.profile: raise RuntimeError('wrong revision or not running')
            a,h=STOCK_SCHEDULERS[self.profile.id]
            if hashlib.sha256(p.block(A(a,288),288)).hexdigest()!=h:raise RuntimeError('stock scheduler required')
            if p.read(A(ROLE_ANCHOR[self.profile.id]))!=0x34420008 or p.read(A(MIRROR_ANCHOR[self.profile.id]))!=0xaf828edc:
                raise RuntimeError('original role initialization anchors required')
            ids.append(meta)
        if ids[0]!=ids[1]:raise RuntimeError('identity mismatch')
        return tuple(ids)

    def try_initialize(self, max_skew=120):
        if self.used: raise RuntimeError('initialization already attempted; restart both VMs')
        ids=self.fingerprints(); a=[snapshot(p,self.profile) for p in self.clients]
        if not all(ready(r,self.profile,i) for i,r in enumerate(a)):return None
        b=[snapshot(p,self.profile) for p in self.clients]
        if not all(ready(r,self.profile,i) for i,r in enumerate(b)):return None
        skew=((b[0]['counter']-b[1]['counter']+32768)&65535)-32768
        if abs(skew)>max_skew:return None
        if self.fingerprints()!=ids:return None
        c=[snapshot(p,self.profile) for p in self.clients]
        if not all(ready(r,self.profile,i) for i,r in enumerate(c)):return None
        self.used=True # latch before the first non-atomic memory operation
        d=self.profile.data_delta
        for i in (1,0):
            p=self.clients[i]; latest=snapshot(p,self.profile)
            if not ready(latest,self.profile,i):raise RuntimeError('cold-start state changed before write')
            p.call((W(A(MIRROR[self.profile.id]),1) if i else b'')+W(A(FLAGS+d),0x69 if i else 0x61))
            if p.read(A(FLAGS+d))!=(0x69 if i else 0x61) or p.read(A(MIRROR[self.profile.id]))!=i:
                raise RuntimeError('initialization readback failed')
        return {'before':c,'after':[snapshot(p,self.profile) for p in self.clients],'skew':skew}
