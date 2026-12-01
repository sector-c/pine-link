"""Opt-in host-only recovery for explicitly offered GT3 research residents.

Enabled explicitly through HubManager; advance runs on its owner thread.
Discovery, ports and
session cleanup belong to the existing hub. A fresh external installation
record is required; no guest allocation, patching, publication or VM control.
"""
from dataclasses import dataclass
import math
import struct
import subprocess
import time

from hub.discovery import normalize_endpoint
from hub.node import NodeToken
from research.gt3.native_session_lifecycle import GT3


@dataclass(frozen=True)
class ResidentOffer:
    endpoint: str
    token: NodeToken
    generation: int
    handler: int
    arena_base: int
    bootstrap_base: int


@dataclass(frozen=True)
class RecoveryState:
    endpoint: str
    state: str
    session: int = 0
    generation: int = 0
    detail: str = ''
    write_authorized: bool = False


@dataclass
class _Slot:
    offer: ResidentOffer | None = None
    session: int = 0
    driver: object = None
    retry_at: float = 0.0
    detail: str = ''


class NativeRecovery:
    def __init__(self, hub, endpoints, *, sampler_factory, cooldown=2.0, clock=time.monotonic):
        names = tuple(normalize_endpoint(e) for e in endpoints)
        configured = {n.endpoint for n in hub.snapshot()}
        if (not names or len(set(names)) != len(names) or not set(names) <= configured
                or type(cooldown) not in (int, float) or not math.isfinite(cooldown)
                or not 0 < cooldown <= 60 or not callable(clock)):
            raise ValueError('explicit configured endpoints and finite recovery cooldown required')
        if not callable(sampler_factory):
            raise ValueError('explicit independent read-only evidence sampler factory required')
        self.sampler_factory = sampler_factory
        self.hub, self.cooldown, self.clock = hub, cooldown, clock
        self._slots = {name: _Slot() for name in names}
        self._used = set()
        self._last = None
        self.closed = False

    def _now(self):
        try:
            now = self.clock()
        except Exception:
            self.close()
            raise
        if (type(now) not in (int, float) or not math.isfinite(now) or now < 0
                or (self._last is not None and now < self._last)):
            self.close()
            raise RuntimeError('invalid recovery clock')
        self._last = now
        return now

    @staticmethod
    def _available(node):
        return (node is not None and node.info == (GT3, 0)
                and node.protocol_relation == 'selected' and not node.session
                and not node.quarantined and not node.discovery_issue
                and not node.process_owned and node.process is not None
                and node.connection_epoch is not None)

    def _reap(self, slot, now):
        if slot.driver is not None and slot.driver.closed:
            slot.driver = None
            slot.session = 0
            slot.offer = None
            slot.retry_at = now + self.cooldown
            slot.detail = 'old lease retired; fresh external resident required'

    def offer(self, record):
        """Accept a one-shot host-audited record tied to the current node token.

        The record is not itself evidence of an installed resident. The hub
        rebuilds the expected image and the pinned collector checks actual RAM.
        No guest-provided addresses are used to discover a candidate.
        """
        if self.closed or self.hub.closed or type(record) is not ResidentOffer:
            raise ValueError('open recovery coordinator and explicit offer required')
        name = normalize_endpoint(record.endpoint)
        slot = self._slots.get(name)
        if slot is None:
            raise ValueError('endpoint not configured for native recovery')
        now = self._now()
        self._reap(slot, now)
        node = next((n for n in self.hub.snapshot() if n.endpoint == name), None)
        if (slot.driver is not None or slot.offer is not None
                or not self._available(node) or record.token != node.token):
            raise ValueError('fresh available node token and no outstanding offer required')
        if (type(record.generation) is not int or not 0 < record.generation <= 0xffffffff
                or record.generation in self._used):
            raise ValueError('fresh unused guest generation required')
        # Burn on acceptance, even if the offer later becomes stale or fails.
        self._used.add(record.generation)
        slot.offer = record
        slot.detail = ''

    def advance(self):
        """One bounded admission attempt per slot after discovery and cooldown."""
        if self.closed or self.hub.closed:
            return ()
        now = self._now()
        nodes = {n.endpoint: n for n in self.hub.snapshot()}
        rows = []
        for name, slot in self._slots.items():
            self._reap(slot, now)
            node = nodes.get(name)
            if slot.driver is not None:
                row = slot.driver.latest
                state = ('active-observation' if row is not None and slot.driver.callback_scope is not None
                         else 'qualifying')
                rows.append(RecoveryState(name, state, slot.session, slot.driver.guard.generation))
                continue
            record = slot.offer
            if record is not None and (not self._available(node) or record.token != node.token):
                slot.offer = record = None
                slot.detail = 'offer invalidated by discovery or selection change'
                slot.retry_at = now + self.cooldown
            if now < slot.retry_at:
                rows.append(RecoveryState(name, 'cooldown', detail=slot.detail))
                continue
            if record is None:
                state = 'awaiting-fresh-resident' if self._available(node) else 'rediscovering'
                rows.append(RecoveryState(name, state, detail=slot.detail))
                continue
            slot.offer = None
            try:
                from adapters.gt3.native_session import NativeLifecycleDriver
                from research.gt3.native_session_lifecycle import NativeSessionContinuity
                _, entry, token = self.hub._direct_gt3_entry(name, record.token)
                guard = NativeSessionContinuity(
                    pid=token.process.pid, starttime=token.process.start_ticks,
                    inode=entry.target.key[2], generation=record.generation,
                    handler=record.handler, clock=self.clock)
                sampler = self.sampler_factory(guard, record)
                driver = NativeLifecycleDriver(guard, sampler, track_callbacks=True)
                sid = self.hub.start_gt3_native_monitor(name, driver, expected_token=record.token)
            except (OSError, EOFError, RuntimeError, ValueError, KeyError,
                    struct.error, subprocess.SubprocessError) as exc:
                slot.retry_at = now + self.cooldown
                slot.detail = str(exc)
                rows.append(RecoveryState(name, 'cooldown', detail=slot.detail))
                continue
            slot.driver, slot.session = driver, sid
            rows.append(RecoveryState(name, 'qualifying', sid, record.generation))
        return tuple(rows)

    def driver(self, endpoint):
        """Current observation only; callers must still use its scoped ledger."""
        slot = self._slots[normalize_endpoint(endpoint)]
        return slot.driver if slot.driver is not None and slot.driver.latest is not None else None

    def close(self):
        if self.closed:
            return
        self.closed = True
        for slot in self._slots.values():
            if slot.driver is not None and not slot.driver.closed and not self.hub.closed:
                self.hub.stop_session(slot.session)
            slot.offer = slot.driver = None
            slot.session = 0
