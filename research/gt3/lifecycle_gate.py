"""Host-side, offline-only GT3 arena release safety model.

No PINE IO and no native allocator calls. The external native integration still
must produce trustworthy evidence; caller booleans alone are NOT proof.
Fail closed: a worker 'exit requested' marker never authorizes freeing RAM.
"""
from dataclasses import dataclass
from enum import Enum

from research.gt3.build_guest import Arena


class Phase(str, Enum):
    OWNED = 'owned'
    ACTIVE = 'active'
    DRAINING = 'draining'
    EXIT_REPORTED = 'exit_reported'
    REAPED = 'reaped'
    PATCHES_RESTORED = 'patches_restored'
    FREED = 'freed'
    FAULTED = 'faulted'


@dataclass
class Lease:
    endpoint: str
    generation: int
    arena: Arena
    thread_id: int | None = None
    phase: Phase = Phase.OWNED

    def __post_init__(self):
        if not self.endpoint or type(self.generation) is not int or self.generation < 1:
            raise ValueError('native allocation requires endpoint and positive session generation')
        if not isinstance(self.arena, Arena):
            raise ValueError('invalid native arena')

    def _advance(self, expected, destination):
        if self.phase != expected:
            raise RuntimeError(f'unsafe lifecycle transition {self.phase} -> {destination}')
        self.phase = destination

    def running(self, thread_id):
        if type(thread_id) is not int or not 0 < thread_id < 256:
            raise ValueError('invalid EE worker thread ID')
        self._advance(Phase.OWNED, Phase.ACTIVE)
        self.thread_id = thread_id

    def stop_requested(self):
        self._advance(Phase.ACTIVE, Phase.DRAINING)

    def worker_exit_requested(self, *, phase, requests_idle, callback_idle):
        # Guest phase 3 precedes ExitThread; it does not prove that the EE
        # kernel has finished with the worker stack.
        if phase != 3 or requests_idle is not True or callback_idle is not True:
            raise RuntimeError('outstanding guest RPC/callback activity or missing exit phase')
        self._advance(Phase.DRAINING, Phase.EXIT_REPORTED)

    def worker_deleted(self, *, reaper_thread_id, dormant_observed, delete_result,
                       post_delete_status):
        # The stock GT3 USA 1.10 BIOS was observed returning the deleted
        # thread's ID from DeleteThread and returning status 0 afterward.
        # A returned ID alone cannot prove deletion. Require a separate
        # status query reporting zero before permitting hook restoration/free.
        if (reaper_thread_id != self.thread_id or dormant_observed is not True
                or type(delete_result) is not int
                or delete_result not in (0, self.thread_id)
                or type(post_delete_status) is not int or post_delete_status != 0):
            raise RuntimeError('worker not demonstrably dormant and deleted by guest-side reaper')
        self._advance(Phase.EXIT_REPORTED, Phase.REAPED)

    def original_hooks_restored(self, *, original_words_verified, guest_cache_synced):
        if original_words_verified is not True or guest_cache_synced is not True:
            raise RuntimeError('original code or guest instruction cache restoration unverified')
        self._advance(Phase.REAPED, Phase.PATCHES_RESTORED)

    def native_release_confirmed(self, *, native_free_result, same_allocation_generation):
        if native_free_result is not True or same_allocation_generation is not True:
            raise RuntimeError('native allocation was not safely released')
        self._advance(Phase.PATCHES_RESTORED, Phase.FREED)

    def poison(self):
        if self.phase != Phase.FREED:
            self.phase = Phase.FAULTED


class LeaseBook:
    """Per-VM allocation identities; identical EE addresses across VMs are fine."""
    def __init__(self):
        self.leases = {}

    def add(self, lease):
        if not isinstance(lease, Lease):
            raise ValueError('invalid lease')
        if (lease.endpoint, lease.generation) in self.leases:
            raise RuntimeError('duplicate allocation generation')
        for other in self.leases.values():
            if other.endpoint != lease.endpoint or other.phase == Phase.FREED:
                continue
            a, b = other.arena, lease.arena
            if max(a.base, b.base) < min(a.base + a.size, b.base + b.size):
                raise RuntimeError('overlapping live EE arenas in one emulator')
        self.leases[(lease.endpoint, lease.generation)] = lease
        return lease

    def disconnect(self, endpoint):
        for other in self.leases.values():
            if other.endpoint == endpoint:
                other.poison()
