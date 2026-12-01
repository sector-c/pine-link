"""Read-only, fail-closed GT3 USA 1.10 native resident continuity guard.

This guard cannot prove a stock-PCXS2 VM epoch. Identical snapshots can be
replayed by a savestate without any observable PINE event. No guest writes,
emulator lifecycle actions or publication authority are exposed.
"""
from dataclasses import dataclass
import math
import time

GT3 = ('pbpx-95503', '8aa991b0', '1.10')
RETIRE_OK = 0x52544F4B

class LifecycleLost(RuntimeError):
    pass

@dataclass(frozen=True)
class Evidence:
    process_pid: int
    process_starttime: int
    socket_inode: int
    identity: tuple
    vm_state: int
    original_malloc: bool
    proposed_hooks_match: bool
    resident_prefix_match: bool
    bootstrap_retired: bool
    server_handler: int
    generation: int
    ready: int
    handoff: int
    thread: int
    heartbeat: int
    returned_id: int
    returned_generation: int
    fault: int
    event_state: int

@dataclass(frozen=True)
class Continuity:
    phase: str
    last_heartbeat: int
    last_ack: int
    generation: int
    read_only: bool = True
    write_authorized: bool = False
    reset_epoch_proven: bool = False
    heartbeat_advanced: bool = False

class NativeSessionContinuity:
    """A sticky read-only evidence gate. Observations must be independently pinned.

    The host owns the observation input, not the emulator. A reset/savestate
    entirely between observations cannot be detected by this model.
    """
    def __init__(self, *, pid, starttime, inode, generation, handler,
                 max_gap=2.0, max_stall=5.0, clock=time.monotonic):
        if (type(pid) is not int or pid <= 0 or type(starttime) is not int or
            starttime <= 0 or type(inode) is not int or inode <= 0 or
            type(generation) is not int or not 0 < generation <= 0xffffffff or
            type(handler) is not int or handler < 0x100000 or
            handler >= 0x2000000 or handler % 4):
            raise ValueError('explicit nonzero process/socket/guest identity required')
        if (not callable(clock) or any(type(v) not in (int, float) or
                not math.isfinite(v) or v <= 0 for v in (max_gap, max_stall))):
            raise ValueError('positive finite observation and stall limits required')
        self.clock, self.max_gap, self.max_stall = clock, max_gap, max_stall
        self.last_observation = self.last_progress = None
        self.pid, self.starttime, self.inode = pid, starttime, inode
        self.generation, self.handler = generation, handler
        self.failed = False
        self.phase = 'new'
        self.thread = None
        self.heartbeat = None
        self.ack = 0

    def _fail(self, reason):
        self.failed = True
        raise LifecycleLost(reason)

    def check_deadline(self):
        """Check host-side freshness even when no new sample is available.

        The caller must schedule this check; it is not an emulator epoch.
        """
        if self.failed:
            raise LifecycleLost('lease permanently faulted; no implicit rejoin')
        try:
            now = self.clock()
        except Exception as exc:
            self._fail(f'observation clock unavailable: {exc}')
        if (type(now) not in (int, float) or not math.isfinite(now) or
                now < 0 or (self.last_observation is not None and
                            now < self.last_observation)):
            self._fail('invalid or regressing observation clock')
        if (self.last_observation is not None and
                now - self.last_observation >= self.max_gap):
            self._fail('observation deadline exceeded')
        if (self.last_progress is not None and
                now - self.last_progress >= self.max_stall):
            self._fail('worker heartbeat deadline exceeded')
        return now

    def observe(self, sample):
        if self.failed:
            raise LifecycleLost('lease permanently faulted; no implicit rejoin')
        now = self.check_deadline()
        if type(sample) is not Evidence:
            self._fail('missing or malformed evidence')
        numeric = ('process_pid', 'process_starttime', 'socket_inode',
                   'vm_state', 'server_handler', 'generation', 'ready',
                   'handoff', 'thread', 'heartbeat', 'returned_id',
                   'returned_generation', 'fault', 'event_state')
        if any(type(getattr(sample, k)) is not int or getattr(sample, k) < 0 for k in numeric):
            self._fail('bad numeric evidence')
        if any(getattr(sample, k) > 0xffffffff for k in numeric[3:]):
            self._fail('guest evidence outside uint32 range')
        if any(type(getattr(sample, k)) is not bool for k in (
                'original_malloc', 'proposed_hooks_match',
                'resident_prefix_match', 'bootstrap_retired')):
            self._fail('bad boolean evidence')
        if (sample.process_pid, sample.process_starttime, sample.socket_inode) != (
                self.pid, self.starttime, self.inode):
            self._fail('emulator process or PINE socket replaced')
        if sample.identity != GT3:
            self._fail('GT3 identity/revision changed')
        if sample.vm_state != 0:
            self._fail('running VM continuity lost or paused')
        if (not sample.original_malloc or not sample.proposed_hooks_match or
                not sample.resident_prefix_match):
            self._fail('guest code reset/overwritten despite same emulator process')
        if not sample.bootstrap_retired:
            self._fail('bootstrap retirement evidence missing')
        if sample.fault or sample.event_state not in (0, 1):
            self._fail('native worker fault or invalid event')
        if (sample.returned_id < self.ack or
                (sample.returned_id and sample.returned_generation != self.generation)):
            self._fail('acknowledgement reset/replayed/mismatched')
        prelink = (sample.ready, sample.handoff, sample.thread,
                   sample.generation, sample.server_handler) == (
                    0, 0, 0, 0, 0x0026e5c0)
        running = (sample.ready == 1 and sample.handoff == 1 and
                   0 < sample.thread < 256 and
                   sample.generation == self.generation and
                   sample.server_handler == self.handler)
        if self.phase == 'active' and not running:
            self._fail('active guest reverted to prelink or changed ownership')
        if not (prelink or running):
            self._fail('PFWE ownership neither fresh nor active')
        if self.thread is not None and sample.thread != self.thread:
            self._fail('resident worker thread changed')
        if self.heartbeat is not None and sample.heartbeat < self.heartbeat:
            self._fail('worker heartbeat regressed')
        if prelink and (sample.heartbeat or sample.returned_id or sample.event_state):
            self._fail('prelink reported residual callback state')
        advanced = (running and self.phase == 'active' and
                    sample.heartbeat > self.heartbeat)
        if running:
            if self.last_progress is None or advanced:
                self.last_progress = now
            self.phase = 'active'
            self.thread = sample.thread
        else:
            self.phase = 'installed-prelink'
        self.heartbeat = sample.heartbeat
        self.ack = sample.returned_id
        self.last_observation = now
        return Continuity(self.phase, self.heartbeat, self.ack, self.generation,
                          heartbeat_advanced=advanced)

    def gap(self, reason='disconnected or observation interrupted'):
        self._fail(reason)
