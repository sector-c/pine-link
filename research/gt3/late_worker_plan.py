"""Offline GT3 native late-PFIM worker-start plan, not production.

Machine-audits the tail-call shim preserving the eight CallRpc register args,
original stack argument and return address before attempting a worker start.
No guest memory writes, pause, resume or native free.
"""
import struct
from research.gt3.build_guest import Arena, load_segment
from research.gt3.hook_audit import AuditRejected, _jal
from research.gt3.reloc_hooks import guest_symbols
from research.gt3.paused_pfim_bridge import PFIM_REAL_SITES, PausedRealPfimBridge


def audited_late_entry(elf, *, base, mailbox):
    _, code = load_segment(elf, Arena(base, 0x8000))
    syms = guest_symbols(
        elf, required=('native_pfim_late_entry', 'rpc_call', 'native_worker'))
    late, rpc, worker = (syms[x] for x in
                         ('native_pfim_late_entry', 'rpc_call', 'native_worker'))
    if not (base <= late < base + 0x1000 and base <= rpc < base + 0x1000
            and base <= worker < base + 0x1000 and late % 4 == 0):
        raise AuditRejected('late PFIM entry and worker must be inside owned code page')
    off = late - base
    if (len(code)-off) != 0xc0 or code[-4:] != b'\0'*4 or off % 4:
        raise AuditRejected('unexpected late-worker shim extent')
    w = struct.unpack_from('<' + 'I'*(0xbc//4), code, off)
    prefix = (0x27bdff80, 0xffbf0070) + tuple(
        0xffa00000 | (reg << 16) | (0x10+8*(reg-4))
        for reg in range(4,12))
    suffix = (0xdfbf0070,) + tuple(
        0xdfa00000 | (reg << 16) | (0x10+8*(reg-4))
        for reg in range(4,12)) + (
            0x27bd0080, 0x08000000 | ((rpc >> 2) & 0x3ffffff), 0)
    if w[:len(prefix)] != prefix or w[-len(suffix):] != suffix:
        raise AuditRejected('late worker fails original CallRpc ABI restoration')
    if (w[10],w[11],w[12]) != (
            0x3c0c0000 | (mailbox >> 16),
            0x358c0000 | (mailbox & 0xffff), 0x8d8d0b04):
        raise AuditRejected('unexpected worker state admission gate')
    if (w.count(0xad8d0b04) != 2 or w.count(0xad820b14) != 1
            or w.count(_jal(0x00269c30,late)) != 1
            or 0x0000000f not in w or 0x240d0002 not in w
            or 0x240d0004 not in w):
        raise AuditRejected('missing GT3 cooperative startup/poison path')
    hi = (worker + 0x8000) >> 16
    if not any(w[i:i+2] == (0x3c040000 | hi,
                           0x24840000 | (worker & 0xffff))
               for i in range(len(w)-1)):
        raise AuditRejected('wrong native worker entry in late PFIM shim')
    return late


class PausedLateWorkerPfimBridge(PausedRealPfimBridge):
    """Disposable paused-VM only, two machine-checked real PFIM redirects."""
    def __init__(self, pine, elf, stock_plan, *,
                 allow_disposable_writes=False):
        super().__init__(pine, elf, stock_plan,
                         allow_disposable_writes=allow_disposable_writes)
        arena = self.pass_through.arena
        late = audited_late_entry(
            elf, base=arena.base, mailbox=arena.mailbox)
        self.replacements = tuple(
            _jal(late,h[0]) if h[0] in PFIM_REAL_SITES else h[2]
            for h in self.hooks)
