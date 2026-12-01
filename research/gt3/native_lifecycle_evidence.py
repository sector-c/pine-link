"""Read-only evidence for the explicitly preinstalled DA02 retirement candidate.

Expected code comes from an offline host build, never guest-provided addresses.
Two bracketed comparisons are not an atomic VM snapshot or a reset epoch.
No installation, callbacks, save/load, process ownership or guest writes.
"""
import struct

from research.gt3.build_guest import Arena
from research.gt3.mailbox_host import MAGIC
from research.gt3.native_boundary import _CONTEXT, _FIELDS, _PFWE, _QUEUE, _SERVER
from research.gt3.native_session_lifecycle import Evidence, GT3, LifecycleLost, RETIRE_OK
from research.gt3.native_retirement_candidate import build_retiring_commit
from research.gt3.observe_stock import SIGNATURES


class NativeEvidenceCollector:
    """Callable sampler for a single independently pinned native monitor.

    Only the original positive retirement build is supported. Transitional
    worker state, moving registration and inconsistent snapshots fail closed.
    Process/socket fields are supplied by the driver's verified transport;
    the callable must only be used inside its pinned observation boundary.
    """
    def __init__(self, guard, arena, bootstrap_base):
        if not isinstance(arena, Arena) or arena.size != 0x8000:
            raise ValueError('exact native 32 KiB arena required')
        code, _, hooks, symbols, _ = build_retiring_commit(
            arena, guard.generation, bootstrap_base, hold_after=-1)
        if symbols['native_ignore'] != guard.handler:
            raise ValueError('registered handler does not match offline build')
        self.guard = guard
        self.arena = arena
        mb = arena.mailbox
        # One original anchor is also a hook. Compare its proposed value,
        # not the original instruction, for the installed candidate.
        proposed = {a: new for a, _, new in hooks}
        self._static = dict(SIGNATURES)
        self._static.update(proposed)
        self._static.update(zip(range(arena.base, arena.base+len(code), 4),
                                 struct.unpack('<'+'I'*(len(code)//4), code)))
        self._static.update({0x0026c3ac: 0xffb00000,
                             arena.base-8: 0xffffffff, arena.base-4: 0xffffffff,
                             mb+0xb40: RETIRE_OK, mb+0xb38: 0,
                             _CONTEXT+_FIELDS['magic0']: 0xac1dcafe,
                             _CONTEXT+_FIELDS['magic1']: 0xdeadbeaf,
                             _CONTEXT+_FIELDS['recv_buffer']: 0x004aaf40,
                             _CONTEXT+_FIELDS['send_buffer']: 0x004aaf00,
                             _CONTEXT+_FIELDS['server_id']: _PFWE,
                             _CONTEXT+_FIELDS['server_buffer']: 0x004aaf40,
                             _CONTEXT+_FIELDS['server_queue']: _QUEUE,
                             _CONTEXT+_FIELDS['queue_registered']: _SERVER})
        self._runtime = (_CONTEXT+_FIELDS['server_handler'],
                         *(mb+x for x in (0xb00,0xb04,0xb08,0xb0c,0xb10,
                                          0xb14,0xb18,0xb1c,0xb20,0xb24,
                                          0xb28,0xa00)))

    @staticmethod
    def _read(words, addresses):
        values = tuple(words(tuple(addresses)))
        if len(values) != len(addresses) or any(
                type(v) is not int or not 0 <= v <= 0xffffffff for v in values):
            raise LifecycleLost('malformed native memory response')
        return values

    def _check_static(self, words):
        # PINE supports at most 1024 words per request; use explicit bounded
        # groups and check every word, not only a few sample instructions.
        entries = tuple(self._static.items())
        for offset in range(0, len(entries), 128):
            rows = entries[offset:offset+128]
            addresses, expected = zip(*rows)
            values = self._read(words, addresses)
            if values != expected:
                index = next(i for i,(a,b) in enumerate(zip(values, expected)) if a != b)
                raise LifecycleLost(f'native resident evidence differs at {addresses[index]:#010x}')

    def _check_runtime(self, row):
        (handler, magic, ready, heartbeat, stop, phase, thread, generation,
         handoff, ack, ack_generation, fault, event) = row
        if fault or stop or event not in (0, 1):
            raise LifecycleLost('native worker fault, stop or invalid event')
        prelink = row == (0x0026e5c0,)+(0,)*12
        active = (handler == self.guard.handler and magic == MAGIC and
                  ready == 1 and phase == 1 and 0 < thread < 256 and
                  generation == self.guard.generation and handoff == 1 and
                  ((ack == 0 and ack_generation == 0) or
                   (ack > 0 and ack_generation == generation)))
        if not (prelink or active):
            raise LifecycleLost('native registration/worker state is unqualified')

    def __call__(self, words):
        self._check_static(words)
        first = self._read(words, self._runtime)
        second = self._read(words, self._runtime)
        self._check_static(words)
        self._check_runtime(first)
        self._check_runtime(second)
        # The native worker and registration must be stable within a sample.
        # ACK and heartbeat can advance; never accept regressions. This does
        # not prove a callback was delivered or identify an unseen rewind.
        if (any(first[i] != second[i] for i in (0,1,2,4,5,6,7,8)) or
                second[3] < first[3] or second[9] < first[9]):
            raise LifecycleLost('native ownership or counters changed during observation')
        (handler, _, ready, heartbeat, _, _, thread, generation, handoff,
         ack, ack_generation, fault, event) = second
        g = self.guard
        return Evidence(g.pid, g.starttime, g.inode, GT3, 0, True, True, True,
                        True, handler, generation, ready, handoff, thread,
                        heartbeat, ack, ack_generation, fault, event)
