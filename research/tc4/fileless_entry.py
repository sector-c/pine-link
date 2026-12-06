"""Disposable debugger-entry TC4 install, not arbitrary paused-game attach.
Operator must independently observe both EE PCs at original ELF entry.
PINE status alone does not authenticate a PC or reset epoch.
"""
import argparse
import hashlib
import json
import struct
import time
from .native_boundary import inspect_elf
from .stage_rpc_handoff import ENTRY, END, OFFSET, shim_bytes
from .live_rpc_handoff import (Peer, CONTEXTS, MB_OFFSET, OBJ, FLAGS, require,
                               run, private_endpoint, Pine, process_identity)

IDENTITY = ('nm00032','00000000','')
ANCHORS = (0x365c94,0x365ca4,0x364370)
ANCHOR_WORDS = (0x0c0d90b0,0x0c0d9088,0x27bdec40)
COLD_WORDS = (OBJ, FLAGS) + tuple(a for ctx,_ in CONTEXTS.values()
    for a in (ctx+0x10,ctx+0x28,ctx+0x30,*range(ctx+MB_OFFSET,ctx+MB_OFFSET+28,4)))


def check_lease(client,pid,lease):
    epoch,generation = lease
    require(process_identity(pid)==generation and client.connection_is_pinned(epoch)
            and client.connection_snapshot()==(epoch,pid), 'installation lease lost')


def cold_check(client,pid,lease,expected):
    check_lease(client,pid,lease)
    require(client.info()==(IDENTITY,1),'original TC4 must be paused')
    require(client.words(ANCHORS)==ANCHOR_WORDS,'stock TC4 fingerprint mismatch')
    require(client.words(COLD_WORDS)==(0,)*len(COLD_WORDS),'TC4 startup already active')
    require(client.block(ENTRY,len(expected))==expected,'RPC code mismatch')
    require(client.info()==(IDENTITY,1),'VM resumed during inspection')


def install_pair(clients,pids,original,shim):
    """Independent entry-PC verification required; destroy both VMs on fault.
    No replay, rollback of uncertain writes, automatic resume or unpinning.
    """
    require(len(clients)==len(pids)==2 and len(set(pids))==2 and
            len({c.endpoint for c in clients})==2,'distinct pair required')
    require(len(original)==END-ENTRY and 0<len(shim)<=len(original) and
            len(shim)%4==0,'invalid installation window')
    leases=[]
    for client,pid in zip(clients,pids):
        require(client.info()==(IDENTITY,1),'original TC4 must be paused')
        snapshot=client.connection_snapshot()
        generation=process_identity(pid)
        require(snapshot is not None and snapshot[1]==pid and generation is not None,
                'wrong process owner')
        epoch,_=snapshot;client.pin_connection(epoch)
        leases.append((epoch,generation))
    return install_with_leases(clients,pids,leases,original,shim)


def install_with_leases(clients,pids,leases,original,shim):
    """Internal shared write stage. Caller must establish an execution boundary.

    This check alone does not establish a safe PC or thread state.
    """
    require(len(clients)==len(pids)==len(leases)==2 and len(set(pids))==2 and
            len({c.endpoint for c in clients})==2,'distinct pair required')
    require(len(original)==END-ENTRY and 0<len(shim)<=len(original) and
            len(shim)%4==0,'invalid installation window')
    for c,p,l in zip(clients,pids,leases):cold_check(c,p,l,original)
    expected=shim+original[len(shim):]
    for c,p,l in zip(clients,pids,leases):
        cold_check(c,p,l,original)
        c.write_words([(ENTRY+4*i,w) for i,(w,) in enumerate(struct.iter_unpack('<I',shim))])
        cold_check(c,p,l,expected)
    for c,p,l in zip(clients,pids,leases):cold_check(c,p,l,expected)
    return leases


def await_running(clients,pids,leases,shim,seconds=30):
    deadline=time.monotonic()+seconds
    while True:
        states=[]
        for c,p,l in zip(clients,pids,leases):
            check_lease(c,p,l)
            identity,status=c.info()
            require(identity==IDENTITY and status in (0,1),'game or VM changed')
            require(c.block(ENTRY,len(shim))==shim,'installed code changed')
            states.append(status)
        if states==[0,0]:break
        require(time.monotonic()<deadline,'debugger resume deadline')
        time.sleep(.02)
    return [Peer(c,p,shim,installed_lease=l) for c,p,l in zip(clients,pids,leases)]


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('original');ap.add_argument('endpoints',nargs=2)
    ap.add_argument('--pids',type=int,nargs=2,required=True)
    ap.add_argument('--seconds',type=float,default=70)
    ap.add_argument('--confirm-disposable',action='store_true')
    ap.add_argument('--confirm-both-debugger-entry',action='store_true',
                    help='EE PC 0x00100008 observed in both cold debugger windows')
    args=ap.parse_args()
    require(args.confirm_disposable and args.confirm_both_debugger_entry and
            1<=args.seconds<=300,'explicit cold debugger-entry confirmation required')
    original=inspect_elf(args.original);shim=shim_bytes()
    clients=[Pine(private_endpoint(e)) for e in args.endpoints]
    try:
        leases=install_pair(clients,args.pids,original[OFFSET:OFFSET+END-ENTRY],shim)
        print(json.dumps(dict(event='entry_install_verified',bytes_per_vm=len(shim),
                              original_sha256=hashlib.sha256(original).hexdigest(),
                              shim_sha256=hashlib.sha256(shim).hexdigest())),flush=True)
        print('Both installs verified. Resume both debugger windows now.',flush=True)
        peers=await_running(clients,args.pids,leases,shim)
        for peer in peers:
            for ctx,_ in CONTEXTS.values():
                seq,ack=peer.p.words((ctx+MB_OFFSET,ctx+MB_OFFSET+4))
                require(ack==0 and seq in (0,1),'not a fresh handoff')
        run(peers,args.seconds,scope="live debugger-entry RAM-only EE LIBNET substitute; modeled interface/addresses")
    finally:
        for c in clients:c.close()
        print('Destroy both disposable VMs; no reattach, reset, or resume on fault.',flush=True)

if __name__=='__main__':main()
