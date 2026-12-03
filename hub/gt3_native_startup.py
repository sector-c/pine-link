"""Startup policy for the GT3 native-allocator replacement (offline only).

This is the host-side transition contract, not an installer or GUI driver.
The owner-controlled runtime must supply fresh observations from each guest;
no memory writes, emulator commands, or automatic legacy fallback occur here.
"""
from dataclasses import dataclass
from enum import Enum


class Phase(str, Enum):
    BOOT = 'waiting-for-original-boot'
    ALLOCATION = 'waiting-for-native-allocation'
    ARM = 'waiting-for-host-arm'
    INSTALL = 'waiting-for-guest-installation'
    ACTIVE = 'active'
    FAILED = 'failed'


@dataclass(frozen=True)
class PeerStartup:
    original_running: bool = False
    input_owned: bool = False
    arcade_ilink_selected: bool = False
    native_allocation_verified: bool = False
    package_staged: bool = False
    host_armed: bool = False
    installed: bool = False
    worker_ready: bool = False


@dataclass(frozen=True)
class StartupDecision:
    phase: Phase
    detail: str
    ready: bool = False


class NativeAllocatorStartup:
    """Fixed owned cohort, one startup epoch; no fallback or automatic retry.

    Observations must be tied to the same owned process generation in order.
    A caller must independently establish ownership and exclusive input access.
    This model is not permission to perform a live guest modification.
    """
    def __init__(self, peers):
        self.peers = tuple(peers)
        if not 2 <= len(self.peers) <= 8 or len(set(self.peers)) != len(self.peers):
            raise ValueError('2..8 distinct owned process generations required')
        self.decision = StartupDecision(Phase.BOOT, 'waiting for original owned guests')

    def fail(self, detail):
        self.decision = StartupDecision(Phase.FAILED, detail)
        return self.decision

    def observe(self, peers, rows):
        if self.decision.phase == Phase.FAILED:
            return self.decision
        rows = tuple(rows)
        if tuple(peers) != self.peers or len(rows) != len(self.peers):
            return self.fail('cohort generation changed; fresh owned processes required')
        if any(not isinstance(row, PeerStartup) for row in rows):
            return self.fail('invalid startup evidence')
        phase = self.decision.phase
        if phase != Phase.BOOT and not all(r.original_running for r in rows):
            return self.fail('original running guest lost')
        if phase not in (Phase.BOOT, Phase.ACTIVE) and not all(r.input_owned for r in rows):
            return self.fail('exclusive input ownership lost during setup')
        if any(r.worker_ready and not r.installed or r.installed and not r.host_armed
               or r.host_armed and not r.package_staged
               or r.package_staged and not r.native_allocation_verified for r in rows):
            return self.fail('inconsistent native startup receipts')
        if phase == Phase.BOOT:
            if any(r.native_allocation_verified or r.package_staged or r.host_armed
                   or r.installed for r in rows):
                return self.fail('cannot adopt an already staged cohort')
            if all(r.original_running and r.input_owned and r.arcade_ilink_selected for r in rows):
                self.decision = StartupDecision(Phase.ALLOCATION, 'original owned i.LINK selection confirmed')
        elif phase == Phase.ALLOCATION:
            if any(r.package_staged or r.host_armed or r.installed for r in rows):
                return self.fail('staging preceded complete allocation admission')
            if all(r.native_allocation_verified for r in rows):
                self.decision = StartupDecision(Phase.ARM, 'all native allocations verified')
        elif phase == Phase.ARM:
            if not all(r.native_allocation_verified for r in rows):
                return self.fail('native allocation ownership lost')
            if any(r.installed for r in rows):
                return self.fail('guest installation preceded complete host arm')
            if all(r.package_staged and r.host_armed for r in rows):
                self.decision = StartupDecision(Phase.INSTALL, 'all packages staged and host armed')
        elif phase == Phase.INSTALL:
            if not all(r.native_allocation_verified and r.package_staged and r.host_armed for r in rows):
                return self.fail('native staging or host arm lost')
            if all(r.installed and r.worker_ready for r in rows):
                self.decision = StartupDecision(Phase.ACTIVE, 'all native workers ready', True)
        elif phase == Phase.ACTIVE:
            if not all(r.native_allocation_verified and r.package_staged and r.host_armed
                       and r.installed and r.worker_ready for r in rows):
                return self.fail('active native cohort continuity lost')
        return self.decision
