"""Disposable stock GT3 USA 1.10 full-mailbox integration gate.

Research only. This class does not allocate, patch, resume, or free a guest.
It requires all *14* original EE integration hooks, the precise relocated
MIPS adapter load image in a native-owned 32 KiB arena, and a PAUSED VM
before it will service PFIM/PFIS/PFWE. Its callbacks and frame exchanges
are the existing bounded RpcBus model, NOT yet original-game qualified.

The original native_bind callback worker may not have run at the instant
a host attaches. A pre-ready zero magic is therefore allowed ONCE, with
strict latching: if an observed worker disappears or becomes poisoned,
the host faults rather than silently assuming a reconnect/restart.
No host may detach while an instrumented guest can still execute.
"""
from dataclasses import dataclass
from enum import Enum
import hashlib
import struct
import math
import time

from research.gt3.build_guest import Arena, load_segment
from engines.ee_rpc_relay import RpcBus, STATUS
from research.gt3.session_key_announcements import SessionKeyAnnouncements
from research.gt3.control_echo_guard import ControlEchoGuard
from research.gt3.full_driver_plan import integration_plan
from research.gt3.paused_pfim_bridge import verified_pfim_entry
from research.gt3.hook_transaction import IDENTITY
from research.gt3.mailbox_host import MailboxHost, MailboxLayout, MAGIC


class FullHostFault(RuntimeError):
    """Do not restart, free, or resume an uncertain disposable guest."""


class Stage(str, Enum):
    NEW = 'new'
    ACTIVE = 'active'
    FAULTED = 'faulted'
    DISPOSING = 'disposing'
    CLOSED = 'closed'


class MemoryPeer:
    """Minimal one-owner PINE adapter used by the existing MailboxHost."""
    def __init__(self, pine):
        self.pine = pine

    def read(self, address):
        r = self.pine.words((address,))
        if len(r) != 1:
            raise FullHostFault('short guest EE word')
        return r[0]

    def block(self, address, count):
        if (type(address) is not int or address % 4 or type(count) is not int
                or count < 0 or count % 4 or count > 4096):
            raise FullHostFault('unaligned or oversized guest memory request')
        return self.pine.block(address, count)

    def write_block(self, address, data):
        if not isinstance(data, bytes) or address % 4 or len(data) % 4 or len(data) > 4096:
            raise FullHostFault('unsafe guest mailbox write')
        rows = [(address + off, w[0]) for off, w in zip(
            range(0, len(data), 4), struct.iter_unpack('<I', data))]
        self.pine.write_words(rows)


class _LateWorkerHost(MailboxHost):
    def __init__(self, peers, *, heartbeat_timeout=15., clock=time.monotonic,
                 early_topology_status=False, gate_first_pfim_until_topology=False,
                 **kwargs):
        if not math.isfinite(heartbeat_timeout) or not 0 < heartbeat_timeout <= 300:
            raise ValueError('invalid native heartbeat timeout')
        if type(early_topology_status) is not bool or type(gate_first_pfim_until_topology) is not bool:
            raise ValueError('invalid research topology experiment flag')
        if gate_first_pfim_until_topology and not early_topology_status:
            raise ValueError('first PFIM topology gate requires early STATUS experiment')
        super().__init__(peers, **kwargs)
        self.early_topology_status = early_topology_status
        self.gate_first_pfim_until_topology = gate_first_pfim_until_topology
        self._first_pfim_held = {}
        self._first_pfim_released = set()
        self.first_pfim_waits = 0
        self.first_pfim_topology_ready = 0
        self.first_pfim_timeouts = 0
        self.heartbeat_timeout = heartbeat_timeout
        self.clock = clock
        self.heartbeat_progress = {}
        self.paused = set()
        self.seen_magic = {id(p): False for p in self.peers}
        self.ready = {id(p): False for p in self.peers}
        self.heartbeats = {id(p): 0 for p in self.peers}

    def observe_vm(self, p, vm):
        # A pause is intentional, not proof of a dead native worker.
        key = id(p)
        if vm == 1 or key in self.paused:
            self.heartbeat_progress.pop(key, None)
        if vm == 1:
            self.paused.add(key)
        else:
            self.paused.discard(key)

    def _heartbeat_watch(self, key, heartbeat):
        if key in self.paused or not self.ready[key]:
            self.heartbeat_progress.pop(key, None)
            return
        now = self.clock()
        old = self.heartbeat_progress.get(key)
        if old is None or old[0] != heartbeat:
            self.heartbeat_progress[key] = (heartbeat, now)
        elif now-old[1] >= self.heartbeat_timeout:
            raise FullHostFault('native worker heartbeat stalled')


    def verify(self, p, layout):
        # Before binding the normal game's helper has not started our worker.
        magic = p.read(layout.proof)
        key = id(p)
        if magic == 0 and not self.seen_magic[key]:
            return
        if magic != MAGIC:
            raise FullHostFault('disappeared, corrupted, or replaced GT3 native worker')
        self.seen_magic[key] = True
        ready, heartbeat = p.read(layout.proof + 4), p.read(layout.proof + 8)
        if ready not in (0, 1, 2):
            raise FullHostFault('native worker poisoned readiness')
        if self.ready[key] and ready != 1:
            raise FullHostFault('previously active native worker no longer ready')
        if ready == 1 and heartbeat > 0:
            self.ready[key] = True
        if heartbeat < self.heartbeats[key]:
            raise FullHostFault('native worker heartbeat regressed')
        self.heartbeats[key] = heartbeat
        self._heartbeat_watch(key, heartbeat)

    def completions_for(self, i):
        """Opt-in first-PFIM completion ordering for original GT3 USA 1.10.

        The first genuine PFIM control reply is deferred until the native EE
        status block reflects the initial STATUS callback. No synthetic
        traffic, guest status writes or auto input. The first PFIM's guest
        worker remains runnable while its synchronous RPC awaits completion.
        Underlying bus completions are drained once and retained locally, so
        no request is replayed. Timeout after two seconds releases the exact
        original response and records an unqualified fallback, never a fake
        success. Generation changes while held abort rather than replaying a
        stale result. Only peer-local first request ID 1 is eligible.
        """
        rows = self.bus.completions(i)
        if not self.gate_first_pfim_until_topology:
            return rows
        if self.bus.generation != 0:
            if self._first_pfim_held:
                raise RuntimeError('GT3 reset while first PFIM reply held')
            return rows
        accepted = []
        for c in rows:
            if c.request_id == 2 and i not in self._first_pfim_released:
                if i in self._first_pfim_held:
                    raise RuntimeError('duplicate first PFIM reply')
                self._first_pfim_held[i] = c, self.clock()
                self.first_pfim_waits += 1
            else:
                accepted.append(c)
        held = self._first_pfim_held.get(i)
        if held is not None:
            if accepted:
                raise RuntimeError('later completion overtook held first PFIM')
            c, start = held
            now = self.clock()
            if not math.isfinite(now) or now < start:
                raise RuntimeError('GT3 first PFIM gate clock regressed')
            p = self.peers[i]
            # The exact original nodeCount and nodeMask EE addresses are
            # already verified by the stock revision signature/owner gate.
            # A read does not prove a coherent guest frame; only diagnostic.
            count, mask = p.pine.words((0x004AB238, 0x004AB23C))
            expected = len(self.peers), (1 << len(self.peers)) - 1
            if (count, mask) == expected:
                self.first_pfim_topology_ready += 1
            elif now-start >= 2.0:
                self.first_pfim_timeouts += 1
            else:
                return ()
            del self._first_pfim_held[i]
            self._first_pfim_released.add(i)
            return (c,)
        return tuple(accepted)

    def abandon(self):
        self._first_pfim_held.clear()
        super().abandon()

    def can_publish_callback(self, p, layout):
        # Opt-in research experiment, not a validated correction: the initial
        # topology STATUS can reach its own
        # ready native worker even when another console has not yet called
        # PFIM to start its worker. Waiting for *all* workers can force the
        # first console to evaluate a zero-node topology and reset the link.
        # Only the HEAD of that peer's already-queued generation-zero STATUS
        # is eligible. Keep normal cross-peer readiness for every other
        # callback and for all later generations. No guest memory is altered
        # by this policy beyond the existing verified PFWE mailbox contract.
        if all(self.ready.values()):
            return True
        if not self.early_topology_status:
            return False
        i = self.peers.index(p)
        return (self.bus.generation == 0 and self.ready[id(p)]
                and bool(self.events[i]) and self.events[i][0].selector == STATUS)


@dataclass(frozen=True)
class _Arena:
    pine: object
    io: MemoryPeer
    arena: Arena
    elf: bytes
    code: bytes
    hooks: tuple


class FullResidentHost:
    """Two-to-eight original GT3 emulator peers; never auto-installs hooks."""
    def __init__(self, pine_peers, guest_elfs, stock_plan, *, bus=None,
                 explicitly_disposable=False, worker_entry='original-bind',
                 detect_control_echo_storm=False, coalesce_observed_key=False,
                 key_refresh_seconds=None, gate_first_pfim_until_topology=False):
        if explicitly_disposable is not True:
            raise ValueError('disposable original GT3 research permission required')
        if worker_entry not in ('original-bind','late-pfim'):
            raise ValueError('invalid GT3 callback worker entry policy')
        self.worker_entry=worker_entry
        pine_peers = tuple(pine_peers)
        elf_bytes = tuple(guest_elfs)
        if not 2 <= len(pine_peers) <= 8 or len(elf_bytes) != len(pine_peers):
            raise ValueError('2..8 paired original GT3 guests required')
        if len({id(p) for p in pine_peers}) != len(pine_peers):
            raise ValueError('duplicate PINE connection')
        self.items = []
        for pine, raw in zip(pine_peers, elf_bytes):
            if not isinstance(raw, bytes):
                raise TypeError('linked ELF bytes required')
            manifest = integration_plan(raw, stock_plan, worker_entry=worker_entry)
            base = int(manifest['guest_base'], 16)
            arena = Arena(base, 0x8000)
            _, code = load_segment(raw, arena)
            # A valid ELF header and symbol table alone do not authorize
            # execution. Confirm the actual cooperative-stop PFIM machine
            # prologue and guest-owned completed-NOWAIT retirement.
            verified_pfim_entry(raw, code, base=base, mailbox=arena.mailbox)
            hooks = tuple((int(h['address'],16), int(h['original'],16),
                           int(h['proposed'],16)) for h in manifest['hooks'])
            if len(hooks) != 14 or len({h[0] for h in hooks}) != 14:
                raise FullHostFault('wrong 14-site game-specific EE inventory')
            self.items.append(_Arena(pine, MemoryPeer(pine), arena,
                                     raw, code, hooks))
        self.items = tuple(self.items)
        # Explicit research hypothesis, NOT a production transport policy.
        # Keep the default and any caller-supplied bus unchanged.
        self.key_policy = None
        if type(gate_first_pfim_until_topology) is not bool:
            raise ValueError('invalid initial PFIM gate flag')
        if key_refresh_seconds is not None and coalesce_observed_key is not True:
            raise ValueError('key refresh requires explicit observed-key experiment')
        if coalesce_observed_key is True:
            if bus is not None:
                raise ValueError('cannot combine custom bus with observed-key experiment')
            self.key_policy = SessionKeyAnnouncements(refresh_seconds=key_refresh_seconds)
            bus = RpcBus(tuple(f'PINE{i+1:04d}'.encode() for i in range(len(self.items))),
                         control_policy=self.key_policy)
        self.control_guard = (ControlEchoGuard()
                              if detect_control_echo_storm is True else None)
        self.host = _LateWorkerHost(tuple(x.io for x in self.items), bus=bus,
                                    layouts=tuple(MailboxLayout(x.arena.mailbox)
                                                  for x in self.items),
                                    early_topology_status=gate_first_pfim_until_topology,
                                    gate_first_pfim_until_topology=gate_first_pfim_until_topology,
                                    control_guard=self.control_guard)
        self.stage = Stage.NEW
        self.polls = 0

    def _verify(self, *, paused=False):
        for i, x in enumerate(self.items):
            ident, vm = x.pine.info()
            if ident != IDENTITY or vm not in ((1,) if paused else (0, 1)):
                raise FullHostFault(f'guest {i} wrong revision or VM status')
            self.host.observe_vm(x.io, vm)
            addresses = tuple(h[0] for h in x.hooks)
            expected = tuple(h[2] for h in x.hooks)
            if (x.pine.words(addresses) != expected
                    or x.pine.words(addresses) != expected):
                raise FullHostFault(f'guest {i} expected 14 code hooks changed')
            # Readback of linked original EE guest code is a containment
            # precondition, NOT an EE recompiler cache-invalidation proof.
            if hashlib.sha256(x.pine.block(x.arena.base, len(x.code))).digest() != hashlib.sha256(x.code).digest():
                raise FullHostFault(f'guest {i} native adapter bytes differ')
            if x.pine.words((x.arena.base - 8, x.arena.base - 4)) != (0xffffffff,0xffffffff):
                raise FullHostFault(f'guest {i} native-owned Rep markers differ')

    def attach_while_paused(self):
        if self.stage != Stage.NEW:
            raise FullHostFault('one-time full RPC host attachment only')
        try:
            self._verify(paused=True)
            for i,x in enumerate(self.items):
                mb = x.arena.mailbox
                if x.pine.words((mb, mb+0x500, mb+0xa00, mb+0xb00)) != (0,0,0,0):
                    raise FullHostFault(f'guest {i} mailbox not fresh and idle')
        except BaseException:
            self.stage = Stage.FAULTED
            self.host.abandon()
            raise
        self.stage = Stage.ACTIVE

    def poll(self):
        if self.stage != Stage.ACTIVE:
            raise FullHostFault('cannot poll a disconnected or faulted full GT3 host')
        try:
            self._verify()
            self.host.step()
            self.polls += 1
            return self.status()
        except BaseException:
            self.stage = Stage.FAULTED
            self.host.abandon()
            raise

    def status(self):
        return {'stage':self.stage.value, 'polls':self.polls,
                'requests':self.host.submitted, 'completions':self.host.completed,
                'callbacks_published':self.host.callbacks,
                'stale_callbacks_discarded':self.host.stale_callbacks_discarded,
                'traffic':self.host.traffic_snapshot(),
                'native_workers_ready':[self.host.ready[id(x.io)] for x in self.items],
                'worker_heartbeats':[self.host.heartbeats[id(x.io)] for x in self.items],
                'rpc_timeouts':list(self.host.bus.timeouts),
                'worker_entry':self.worker_entry,
                'first_pfim_topology_gate':self.host.gate_first_pfim_until_topology,
                'first_pfim_gate_waits':self.host.first_pfim_waits,
                'first_pfim_gate_ready':self.host.first_pfim_topology_ready,
                'first_pfim_gate_timeouts':self.host.first_pfim_timeouts,
                'observed_key_coalescing':self.key_policy is not None,
                'key_refresh_seconds':None if self.key_policy is None else self.key_policy.refresh_seconds,
                'key_announcements_coalesced':0 if self.key_policy is None else self.key_policy.coalesced,
                'original_game_multiplayer_verified':False,
                'safe_native_hot_free':False, 'ee_jit_coherency_proven':False}

    def release_transport_for_process_disposal(self):
        """Irreversibly stop polling; close the client sockets, not the arena.

        Only the owner-thread disposal supervisor calls this after requesting
        termination of all owned guests. Pinned connections cannot reconnect.
        The host is NOT closed until all processes have been confirmed exited.
        """
        if self.stage == Stage.CLOSED:
            raise FullHostFault('full host was already closed')
        self.stage = Stage.DISPOSING
        self.host.abandon()
        errors = []
        for item in self.items:
            try:
                item.pine.close()
            except Exception as exc:
                errors.append(exc)
        if errors:
            raise FullHostFault('disposal transport close failed') from errors[0]

    def close_after_all_guest_processes_exit(self, *, verified_all_exited=False):
        if verified_all_exited is not True:
            raise FullHostFault('normal detach or native free is not permitted')
        if self.stage == Stage.CLOSED:
            raise FullHostFault('full host was already closed')
        self.host.abandon()
        self.stage = Stage.CLOSED
