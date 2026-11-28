"""Paused-VM transaction guard for research-only, original-SIF GT3 hook probes.

Only handles the 11 GT3 USA 1.10 driver call sites and native-owned,
previously loaded *pass-through* landings. The landings preserve the original
SIF transport; this module NEVER enables an RPC relay.

PINE has no atomic compare-and-write or EE recompiler invalidation primitive.
A valid readback does not establish JIT cache coherence, and a failed write
can already have been applied. Leave the VM PAUSED on every fault and terminate
a disposable instance if safe restoration cannot be independently proven.

This module DOES NOT pause/resume VMs, inject code, allocate/free native RAM,
start workers, authorize hot unload or handle normal game sessions.
"""
from enum import Enum
import hashlib
import struct

from research.gt3.build_guest import Arena, load_segment
from research.gt3.sif_passthrough import manifest

IDENTITY = ('pbpx-95503', '8aa991b0', '1.10')
PAUSED = 1
HEAP_FIRST = 0x004B2C10
HEAP_END = 0x01F00000


class HookFault(RuntimeError):
    """Unsafe/uncertain state. The caller must not resume automatically."""


class HookState(str, Enum):
    NEW = 'new'
    INSTALLED = 'installed'
    RESTORED = 'restored'
    FAULTED = 'faulted'


class PausedSifTransaction:
    """One use per guest allocation generation, no retries or auto-resume."""
    def __init__(self, pine, elf, original_plan, *, allocated_bytes=0x8000,
                 allow_disposable_writes=False):
        if allow_disposable_writes is not True:
            raise ValueError('explicit disposable-write approval required')
        self.report = manifest(elf, original_plan)  # verifies all 11 MIPS landings
        self.arena = Arena(int(self.report['native_arena_base'], 16), allocated_bytes)
        _, self.code = load_segment(elf, self.arena)
        self.code_sha256 = hashlib.sha256(self.code).hexdigest()
        self.hooks = tuple((int(h['address'], 16), int(h['original'], 16),
                            int(h['proposed'], 16), int(h['counter'], 16))
                           for h in self.report['hooks'])
        self.pine = pine
        self.state = HookState.NEW
        self.code_verified = False

    def _paused(self):
        if self.pine.info() != (IDENTITY, PAUSED):
            raise HookFault('wrong GT3 revision or VM not paused')

    def _original_memory(self, expected_column):
        addresses = tuple(h[0] for h in self.hooks)
        expected = tuple(h[expected_column] for h in self.hooks)
        if self.pine.words(addresses) != expected:
            raise HookFault('native GT3 call-site words do not match expected state')
        return addresses, expected

    def preflight(self):
        if self.state != HookState.NEW:
            raise HookFault('preflight only allowed before first write')
        self._paused()
        base = self.arena.base
        header = self.pine.words((base - 16, base - 12, base - 8, base - 4))
        if (len(header) != 4 or header[2:] != (0xFFFFFFFF, 0xFFFFFFFF)
                or not HEAP_FIRST <= header[0] < base
                or not base + self.arena.size <= header[1] <= HEAP_END):
            raise HookFault('no verified native-owned 32 KiB allocation header')
        if self.pine.block(base, len(self.code)) != self.code:
            raise HookFault('relocated pass-through code not loaded exactly')
        if any(self.pine.words(tuple(h[3] for h in self.hooks))):
            raise HookFault('nonzero or stale pass-through counters')
        self._original_memory(1)
        self._paused()
        self.code_verified = True
        return {'original_words': 11, 'native_arena': hex(base),
                'code_sha256': self.code_sha256, 'safe_to_resume': False,
                'native_free_allowed': False}

    def install(self):
        self.preflight()
        addresses = tuple(h[0] for h in self.hooks)
        originals = tuple(h[1] for h in self.hooks)
        replacements = tuple(h[2] for h in self.hooks)
        # A PINE transport failure after invocation leaves *unknown* partial
        # writes. Stop any automatic continuation even if rollback readback
        # appears to match.
        self.state = HookState.FAULTED
        try:
            self.pine.write_words(tuple(zip(addresses, replacements)))
            self._paused()
            if self.pine.words(addresses) != replacements:
                raise HookFault('incomplete or changed JAL installation')
        except BaseException:
            try:
                self._paused()
                self.pine.write_words(tuple(zip(addresses, originals)))
                self._paused()
                self._original_memory(1)
            except BaseException:
                pass
            raise
        self.state = HookState.INSTALLED
        return {'installed': 11, 'original_sif_preserved': True,
                'native_free_allowed': False, 'cache_coherent': False}

    def restore(self):
        if self.state != HookState.INSTALLED:
            raise HookFault('cannot restore unless exactly one installation is active')
        self.state = HookState.FAULTED
        self._paused()
        self._original_memory(2)
        self.pine.write_words(tuple((h[0], h[1]) for h in self.hooks))
        self._paused()
        self._original_memory(1)
        self.state = HookState.RESTORED
        return {'original_words_restored': 11, 'native_free_allowed': False,
                'ee_jit_cache_qualified': False, 'hot_unload_qualified': False}

    def counters(self):
        if self.state != HookState.INSTALLED:
            raise HookFault('counters require active pass-through hooks')
        # May be sampled while the VM runs, but not a coherent frame snapshot.
        return self.pine.words(tuple(h[3] for h in self.hooks))
