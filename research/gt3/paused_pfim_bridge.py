"""Fail-closed, disposable GT3 USA 1.10 two-site PFIM CallRpc bridge.

Offline-tested bridge for *already native-owned and loaded* guest code only.
The original GT3 sites 0x26e8f0 and 0x26ebf0 use the relocated rpc_call;
the other nine original i.LINK sites retain their strictly audited,
original-SIF-preserving pass-through functions.

Does not allocate RAM, bootstrap the adapter, pause/resume PCSX2, clear
guest-owned mailbox state, start a worker, invalidate EE JIT, free memory
or enable production multiplayer. A partial PINE write permanently faults
this disposable transaction. Never run it on a normal game/save.
"""
import struct
from enum import Enum

from research.gt3.hook_audit import AuditRejected, _jal
from research.gt3.reloc_hooks import guest_symbols
from research.gt3.paused_sif_transaction import (
    HookFault, IDENTITY, PAUSED, PausedSifTransaction)

PFIM_REAL_SITES = (0x0026E8F0, 0x0026EBF0)


class BridgeState(str, Enum):
    NEW = 'new'
    ACTIVE = 'active'
    RESTORED = 'restored'
    FAULTED = 'faulted'


def verified_pfim_entry(elf, code, *, base, mailbox):
    """Check actual MIPS prologue and guest-owned NOWAIT retirement paths."""
    addr = guest_symbols(elf, required=('rpc_call',))['rpc_call']
    pos = addr - base
    if pos % 4 or not 0 <= pos <= len(code) - 28:
        raise AuditRejected('PFIM entry is outside the verified guest code')
    words = struct.unpack_from('<' + 'I' * (len(code) // 4), code)
    prefix = [0x3C0C0000 | (mailbox >> 16)]
    if mailbox & 0xFFFF:
        prefix.append(0x358C0000 | (mailbox & 0xFFFF))
    start = pos // 4
    if tuple(words[start:start + len(prefix)]) != tuple(prefix):
        raise AuditRejected('incorrect PFIM mailbox load')
    tail = words[start + len(prefix):start + len(prefix) + 5]
    if (len(tail) < 5 or tail[0] != 0x8D8D0B0C
            or (tail[1] & 0xFFFF0000) != 0x15A00000
            or tail[2] != 0 or tail[3] != 0x3C0D004A
            or tail[4] != 0x35ADB1A8):
        raise AuditRejected('incorrect cooperative PFIM admission prologue')
    # The original legacy worker lacks guest-owned completion retirement.
    # A real NOWAIT request must be retired only when completed/successful.
    if words.count(0xAD800000) < 2 or words.count(0x8D8D0014) < 2:
        raise AuditRejected('guest lacks completed PFIM NOWAIT retirement')
    return addr


class PausedRealPfimBridge:
    """Single-use two-site conversion from transparent SIF to PFIM mailbox."""
    def __init__(self, pine, elf, original_plan, *, allow_disposable_writes=False):
        self.pass_through = PausedSifTransaction(
            pine, elf, original_plan,
            allow_disposable_writes=allow_disposable_writes)
        self.pine = pine
        arena = self.pass_through.arena
        self.rpc_call = verified_pfim_entry(
            elf, self.pass_through.code,
            base=arena.base, mailbox=arena.mailbox)
        self.hooks = self.pass_through.hooks
        targets = {}
        for address, original, transparent, counter in self.hooks:
            if address in PFIM_REAL_SITES:
                targets[address] = _jal(self.rpc_call, address)
        if len(targets) != len(PFIM_REAL_SITES):
            raise AuditRejected('real PFIM target set is not the audited two-site set')
        if any(v == next(h[1] for h in self.hooks if h[0] == k)
               for k, v in targets.items()):
            raise AuditRejected('real PFIM redirect is not a modified JAL')
        self.replacements = tuple(targets.get(h[0], h[2]) for h in self.hooks)
        self.state = BridgeState.NEW

    def _paused(self):
        if self.pine.info() != (IDENTITY, PAUSED):
            raise HookFault('GT3 VM must be paused and exact US 1.10 revision')

    def _quiescent(self):
        mb = self.pass_through.arena.mailbox
        if self.pine.words((mb, mb + 0x500, mb + 0xA00)) != (0, 0, 0):
            raise HookFault('PFIM/PFIS/PFWE mailbox not idle: no hook restoration or hot free')

    def _all_words(self, column):
        got = self.pine.words(tuple(h[0] for h in self.hooks))
        expected = (tuple(h[1] for h in self.hooks) if column == 'original'
                    else tuple(h[2] for h in self.hooks) if column == 'transparent'
                    else self.replacements)
        if got != expected:
            raise HookFault('GT3 original driver JAL set mismatch')

    def _best_effort_rollback(self):
        # A partial PINE write cannot be rolled back transactionally. Attempt
        # restoring exact original words ONLY if the VM remains paused.
        # Even if readback passes, this instance is irrevocably faulted.
        try:
            self._paused()
            self.pine.write_words(tuple((h[0], h[1]) for h in self.hooks))
            self._paused()
            self._all_words('original')
        except (OSError, EOFError, RuntimeError, ValueError):
            pass

    def install(self):
        if self.state != BridgeState.NEW:
            raise HookFault('PFIM bridge is single-use')
        self.state = BridgeState.FAULTED

        # All read-only validation precedes the FIRST write. Never perform a
        # speculative rollback on a failed preflight: that could overwrite
        # foreign code that was not ours to restore.
        self._paused()
        self._quiescent()
        self.pass_through.preflight()
        self._paused()
        self._all_words('original')
        attempted_write = False
        try:
            attempted_write = True
            self.pine.write_words(tuple((h[0], h[2]) for h in self.hooks))
            self._paused()
            self._all_words('transparent')
            self._quiescent()
            pair = tuple((h[0], self.replacements[i]) for i, h in
                         enumerate(self.hooks) if h[0] in PFIM_REAL_SITES)
            self.pine.write_words(pair)
            self._paused()
            self._all_words('mixed')
        except BaseException:
            if attempted_write:
                self._best_effort_rollback()
            raise
        self.state = BridgeState.ACTIVE
        return {'real_game_pfim_sites': list(map(hex, PFIM_REAL_SITES)),
                'other_original_sif_passthrough_sites': 9,
                'allocation': hex(self.pass_through.arena.base),
                'original_game_revision': IDENTITY,
                'native_free_allowed': False,
                'ee_jit_cache_coherent': False,
                'connected_multiplayer': False}

    def restore(self):
        if self.state != BridgeState.ACTIVE:
            raise HookFault('no active real-game PFIM bridge to restore')
        self.state = BridgeState.FAULTED
        self._paused()
        self._quiescent()
        self._all_words('mixed')
        self.pine.write_words(tuple((h[0], h[1]) for h in self.hooks))
        self._paused()
        self._all_words('original')
        self.state = BridgeState.RESTORED
        return {'original_sif_sites_restored': 11,
                'guest_rpc_was_idle': True,
                'native_free_allowed': False,
                'ee_jit_cache_coherent': False}
