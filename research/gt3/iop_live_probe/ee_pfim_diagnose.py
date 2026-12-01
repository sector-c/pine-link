"""Read-only original GT3 EE PFIM/PFIS SIF client-state diagnosis.

Determines whether the EE has called PFIM and is waiting for its original SIF
completion, rather than relying on IOP service counters alone. Supports
original GT3 USA 1.10 only. Zero PINE writes, emulator input or patches.

The mapped context is 0x004AB140 (G003 pdi1394_rpc_internal.h):
cdCtrl at +0x68, cdData at +0x90; both have SifRpcHeader at +0x00.
PS2SDK sifrpc-common.h: packet rec_id +0x10, pkt_addr +0x14,
rpc_id +0x18. A client is busy iff pkt_addr != 0, the RPC IDs match,
and rec_id bit 0 is set, as the RETAIL GT3 sceSifCheckStatRpc checks.\nModern PS2SDK checks bit 1 instead; that ABI is not the original GT3 EE.
"""
import argparse
import json
import time

CTX=0x004AB140
CTRL=CTX+0x68
DATA=CTX+0x90
STATUS=CTX+0xB8
GAME_CRC='8AA991B0'
PACKET_ADDR_MASK=0x1fffffff


def decode_client(words, base):
    """Decode only read-only captured EE words; return busy/uncertain fields."""
    header=words[base]
    rid=words[base+4]
    packet_ptr=header & PACKET_ADDR_MASK
    result={'client':hex(base),'pkt_addr':hex(header),
            'rpc_id':hex(rid),'server':hex(words[base+0x24]),
            'packet_readable':False,'busy':None}
    if header==0:
        result['busy']=False
    elif packet_ptr>0x1ffffff or packet_ptr%4:
        result['error']='invalid SIF packet address'
    elif all((packet_ptr+off) in words for off in (0x10,0x18)):
        rec=words[packet_ptr+0x10]
        rpc=words[packet_ptr+0x18]
        result.update(packet_readable=True,packet_rec_id=hex(rec),
                      packet_rpc_id=hex(rpc),
                      busy=bool(rid==rpc and (rec&1)))
    else:
        result['error']='SIF packet not captured'
    return result


def read_snapshot(pine):
    """Read original client and driver state, then each active packet."""
    addr=[CTRL+i*4 for i in range(16)]+[DATA+i*4 for i in range(16)]
    addr += [STATUS+0x40,STATUS+0x44,0x00350FC8,0x00353200]
    values=pine.words(addr)
    memory=dict(zip(addr,values))
    for base in (CTRL,DATA):
        packet=memory[base]&PACKET_ADDR_MASK
        if 0x1000<=packet<=0x1ffffe0 and packet%4==0:
            fields=[packet+0x10,packet+0x18]
            got=pine.words(fields)
            memory.update(zip(fields,got))
    return {
        'pfim':decode_client(memory,CTRL),
        'pfis':decode_client(memory,DATA),
        'node_count':memory[STATUS+0x40],
        'node_mask':memory[STATUS+0x44],
        'connect_countdown':memory[0x00350FC8],
        'own_slot':memory[0x00353200],
    }


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('socket',nargs='+',help='one or two isolated local PINE sockets')
    ap.add_argument('--seconds',type=float,default=20)
    ap.add_argument('--interval',type=float,default=.5)
    a=ap.parse_args()
    if not 0<a.seconds<=300 or not .05<=a.interval<=10:
        ap.error('bounded duration and sampling interval required')
    from pine_sol import Pine
    peers=[Pine(sock) for sock in a.socket]
    try:
        end=time.monotonic()+a.seconds
        while time.monotonic()<end:
            for index,p in enumerate(peers):
                try: print(json.dumps({'console':index,**read_snapshot(p)}),flush=True)
                except (OSError,RuntimeError,ValueError) as exc:
                    print(json.dumps({'console':index,'read_error':str(exc)}),flush=True)
            time.sleep(a.interval)
    finally:
        for p in peers:p.close()


if __name__=='__main__':
    main()
