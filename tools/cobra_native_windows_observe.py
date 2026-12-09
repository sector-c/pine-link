"""Read-only Windows Cobra pair preflight; does not implement multiplayer."""
import argparse
import json
from pathlib import Path
import sys
import time

from arcade_profiles import EX, JP


def sample(peer, profile, clock=time.monotonic):
    """Fixed original context reads, no descriptor/payload writes or pause calls."""
    if profile is not EX and profile is not JP:
        raise ValueError('known Cobra revision required')
    d=profile.data_delta
    def words(addresses):
        return list(peer.client.words(tuple(0x80000000+a for a in addresses)))
    peer.check()
    before=peer.client.info()
    if before[0][0]!='nm00021' or before[1]!=0:
        raise RuntimeError('running original Cobra required')
    anchors=tuple(a for a,_ in profile.signatures)
    if words(anchors)!=[w for _,w in profile.signatures]:
        raise RuntimeError('original Cobra fingerprint mismatch')
    contexts={};heads={}
    for name,address in (('configuration',0xc50fc0+d),('tx',0xc73080+d),('rx',0xc73900+d)):
        contexts[name]=words(range(address,address+64,4))
        heads[name]=words((address+64,))[0]
    state=words(tuple(a+d for a in (0xc74190,0xc741a4,0xc741b0,0xc741b4,0xc741b8,0xc741bc,0xcf4e1c)))
    bind=words((0x4873fc+d,))[0]
    if peer.client.info()!=before or words(anchors)!=[w for _,w in profile.signatures]:
        raise RuntimeError('game identity changed during observation')
    peer.check()
    return {'t':clock(),'endpoint':peer.endpoint,'revision':profile.id,'role':state[-1],
            'configuration_bind':bind,'socket_service':[contexts[k][4] for k in ('tx','rx')],
            'socket_capacity':[contexts[k][12] for k in ('tx','rx')],
            'socket_handles':state[2:5],'ports':state[:2],'flags':state[5],
            'rpc_active':[contexts[k][0]!=0 for k in ('tx','rx')],
            'rpc_ids':[contexts[k][1] for k in ('tx','rx')],
            'rx_result_word':heads['rx'],'installation_allowed':False}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('slots',nargs=2)
    p.add_argument('--revision',required=True,choices=('EX','JP'))
    p.add_argument('--seconds',type=int,default=30)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args(argv)
    if sys.platform!='win32':p.error('Windows only')
    if not 1<=a.seconds<=120:p.error('seconds must be 1..120')
    if any(not s.isdecimal() or not 1<=int(s)<=65535 for s in a.slots) or len(set(map(int,a.slots)))!=2:
        p.error('distinct numeric local ports required')
    from adapters.cobra.windows_direct import pinned_windows_pair
    from platforms.windows import WindowsBackend
    from pine_sol import Pine
    profile=EX if a.revision=='EX' else JP
    with a.output.open('x',encoding='utf-8',buffering=1) as f:
        with pinned_windows_pair(a.slots,a.seconds+60,backend=WindowsBackend(),client_factory=Pine) as (peers,health,_):
            start=time.monotonic();roles=None
            while time.monotonic()-start<a.seconds:
                health();rows=[sample(peer,profile,lambda:round(time.monotonic()-start,6)) for peer in peers]
                new_roles=tuple(r['role'] for r in rows)
                if set(new_roles)!={0,1} or (roles is not None and roles!=new_roles):
                    raise RuntimeError('complementary stable native roles required')
                roles=new_roles
                for row in rows:
                    f.write(json.dumps(row)+'\n')
                print('Cobra native preflight:',[(r['role'],r['configuration_bind'],r['socket_handles'],r['rx_result_word']) for r in rows],flush=True)
                time.sleep(.1)
    print('Read-only preflight complete; no relay installed:',a.output,flush=True)


if __name__=='__main__':main()
