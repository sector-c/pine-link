"""Experimental two-phase staging for strictly owned disposable GT3 guests.

Never callable from normal PiNE.LINK startup. Does not patch original code:
only the verified excluded heap arena and its READY word are written. Caller
must lock guest UI input across this operation, attach the native host before
permitting i.LINK entry, and dispose ALL owned guests after any exception.
"""
import hashlib
import socket
import struct
import time

from research.gt3.automatic_guest_hook_transaction import (
    ADAPTER_BASE, HEAP_BASE, EARLY_BIND, READY_ADDR, STATUS_ADDR,
    FULL_CANDIDATE_DIGEST, build)
from research.gt3.permanent_core_gate_boot import GATE, DISPATCH, gate_words, jump
from research.gt3.hook_transaction import IDENTITY


class StageRejected(RuntimeError):
    pass


def _owned(peer, process):
    if (process.poll() is not None or type(process.pid) is not int or
            not hasattr(socket, 'SO_PEERCRED')):
        raise StageRejected('owned running Linux process required')
    sock = peer.sock
    if sock.family != socket.AF_UNIX:
        raise StageRejected('only private local Unix PINE sockets permitted')
    pid, uid, gid = struct.unpack('3i', sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    if pid != process.pid:
        raise StageRejected('PINE socket process does not match owned guest')
    if peer.info() != (IDENTITY, 0):
        raise StageRejected('unexpected guest identity')


def _preflight(peer, process, pkg, *, require_zero=True):
    _owned(peer, process)
    fixed = {0x003531D0: 0x004BAC3C, 0x003531C8: HEAP_BASE,
             DISPATCH: jump(3, DISPATCH, GATE), 0x001152D0: 0x0200202D,
             EARLY_BIND: 0x0C09B94C, READY_ADDR: 0, STATUS_ADDR: 0,
             **{GATE+4*i: word for i, word in enumerate(gate_words())},
             **{addr: old for addr, old, new in pkg['hooks']}}
    if tuple(peer.words(tuple(fixed))) != tuple(fixed.values()):
        raise StageRejected('CORE gate, code inventory, or readiness differs')
    driver = tuple(peer.words((0x00352CB4, 0x00352CB8, 0x00352CC0,
                               0x004AB238, 0x004AB23C)))
    if len(driver) != 5 or driver[0] != 0 or not driver[1] or any(driver[i] for i in (2,3,4)):
        raise StageRejected('driver not in original idle pre-link state')
    if require_zero:
        for addr in range(ADAPTER_BASE, HEAP_BASE, 4096):
            if any(peer.block(addr, min(4096, HEAP_BASE-addr))):
                raise StageRejected('reserved memory not initially blank')
    return driver


def stage_cohort(peers, processes, package=None, *, explicitly_disposable=False,
                 sleep=time.sleep):
    """Stage BOTH then arm BOTH; never invoke a guest or host input command.

    Caller owns synchronous disposal of all guests if a rejection occurs,
    including a rejection after the first READY word has been published.
    """
    peers, processes = tuple(peers), tuple(processes)
    if (explicitly_disposable is not True or len(peers) < 2 or len(peers) > 8 or
            len(peers) != len(processes) or len({id(x) for x in peers}) != len(peers) or
            len({p.pid for p in processes}) != len(processes)):
        raise StageRejected('distinct explicitly owned disposable peers required')
    pkg = package if package is not None else build()
    payload = pkg['code']
    if (pkg.get('installer') != 0x004B3340 or
            pkg.get('code_sha256') != FULL_CANDIDATE_DIGEST or
            hashlib.sha256(payload).hexdigest() != FULL_CANDIDATE_DIGEST or
            len(payload) != 2468 or len(pkg.get('hooks', ())) != 13 or
            ADAPTER_BASE + len(payload) >= READY_ADDR):
        raise StageRejected('reconstructed guest payload differs from live candidate')
    original_rows = tuple(pkg['hooks'])
    if len({a for a, _, _ in original_rows}) != 13 or EARLY_BIND in {a for a, _, _ in original_rows}:
        raise StageRejected('unexpected 13-site inventory')
    first = [_preflight(peer, proc, pkg) for peer, proc in zip(peers, processes)]
    sleep(.35)
    if [_preflight(peer, proc, pkg) for peer, proc in zip(peers, processes)] != first:
        raise StageRejected('driver changed during admission window')
    writes = tuple((ADAPTER_BASE + 4*i, value) for i, (value,) in
                   enumerate(struct.iter_unpack('<I', payload)))
    for peer, proc in zip(peers, processes):
        _owned(peer, proc)
        peer.write_words(writes)
        if (peer.block(ADAPTER_BASE, len(payload)) != payload or
                tuple(peer.words((READY_ADDR, STATUS_ADDR))) != (0, 0)):
            raise StageRejected('resident upload readback or readiness changed')
        if tuple(peer.words(tuple(a for a, _, _ in original_rows))) != tuple(o for a, o, _ in original_rows):
            raise StageRejected('original instruction sites changed before arming')
    # No guest inputs must be sent until native host attachment succeeds.
    for peer, proc in zip(peers, processes):
        _owned(peer, proc)
        if tuple(peer.words((READY_ADDR, STATUS_ADDR))) != (0, 0):
            raise StageRejected('readiness changed before arming')
        peer.write_words(((READY_ADDR, pkg['installer']),))
        if tuple(peer.words((READY_ADDR, STATUS_ADDR))) != (pkg['installer'], 0):
            raise StageRejected('arm readback failed')
    return {'staged': len(peers), 'armed': len(peers),
            'states': tuple(0 for _ in peers),
            'payload_sha256': FULL_CANDIDATE_DIGEST,
            'requires_host_attachment_before_guest_input': True,
            'safe_for_production': False}
