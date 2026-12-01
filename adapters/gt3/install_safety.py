"""GT3 fail-closed native installation contract. NOT a stock-PINE installer.

PINE provides no atomic EE/IOP/JIT execution lease or authenticated reset epoch.
This file has no direct memory read/write functions and is never auto-invoked.
Only a separately audited emulator-owned provider may implement transact().
The Python protocol/interface is not a security attestation by itself.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from hashlib import sha256
import re

GT3_IDENTITY = ('pbpx-95503', '8aa991b0', '1.10')
PROTOCOL = 'pine-gt3-atomic-install-v1'
RESIDENT_IMAGE_BYTES = 3952
GUEST_HEAP_BYTES = 32768
ORIGINAL_HOOKS = (
    (0x0026e8f0, 0x0c0a22da), (0x0026ea00, 0x0c0a22da),
    (0x0026ea68, 0x0c0a22da), (0x0026eac4, 0x0c0a22da),
    (0x0026eb04, 0x0c0a22da), (0x0026ebf0, 0x0c0a22da),
    (0x0026ec90, 0x0c0a22da), (0x0026e8ac, 0x0c0a2356),
    (0x0026e97c, 0x0c0a2356), (0x0026ebb4, 0x0c0a2356),
    (0x0026ec60, 0x0c0a2356), (0x0026e4f4, 0x3c060027),
    (0x0026e50c, 0x24c6e5c0), (0x00102ac8, 0x0c09b94c),
)
MANDATORY = (
    'exclusive_ee_cpu', 'controlled_iop_boundary',
    'coherent_ee_instruction_cache', 'authenticated_vm_epoch',
    'native_guest_allocation', 'guest_owned_commit',
    'compare_original_hooks', 'uncertain_result_quarantine',
)


class InstallationUnavailable(RuntimeError):
    """No qualifying execution boundary; no attempt made."""


class InstallationUncertain(RuntimeError):
    """Provider was called; outcome unknown. Restart the affected process."""


def _positive_integer(value, bits=64):
    return type(value) is int and 0 < value < (1 << bits)


@dataclass(frozen=True)
class VmIdentity:
    process_pid: int
    process_start_ticks: int
    unix_socket_inode: int
    transport_epoch: int
    vm_epoch: int
    revision: tuple = GT3_IDENTITY

    def __post_init__(self):
        # vm_epoch must come from a new emulator service. PINE cannot supply it.
        if (any(not _positive_integer(n) for n in (
                self.process_pid, self.process_start_ticks,
                self.unix_socket_inode, self.transport_epoch, self.vm_epoch))
                or type(self.revision) is not tuple
                or self.revision != GT3_IDENTITY):
            raise ValueError('exact GT3 process, transport and VM epoch required')

    @property
    def process_key(self):
        return self.process_pid, self.process_start_ticks


@dataclass(frozen=True)
class HookWord:
    address: int
    original: int
    proposed: int

    def __post_init__(self):
        if (type(self.address) is not int
                or not 0x100000 <= self.address < 0x2000000
                or self.address % 4
                or any(type(n) is not int or not 0 <= n <= 0xffffffff
                       for n in (self.original, self.proposed))
                or self.original == self.proposed):
            raise ValueError('invalid hook original/proposed instruction')


@dataclass(frozen=True)
class InstallIntent:
    """Offline-reviewed candidate; a caller-provided digest is NOT authenticity."""
    vm: VmIdentity
    generation: int
    compiled_payload: bytes
    expected_sha256: str
    hooks: tuple
    arena_base: int
    bootstrap_base: int
    guest_heap_bytes: int = GUEST_HEAP_BYTES

    def __post_init__(self):
        if (type(self.vm) is not VmIdentity
                or not _positive_integer(self.generation, 32)
                or type(self.compiled_payload) is not bytes
                or len(self.compiled_payload) != RESIDENT_IMAGE_BYTES
                or type(self.expected_sha256) is not str
                or re.fullmatch('[0-9a-f]{64}', self.expected_sha256) is None
                or sha256(self.compiled_payload).hexdigest() != self.expected_sha256
                or type(self.hooks) is not tuple
                or len(self.hooks) != len(ORIGINAL_HOOKS)
                or any(type(h) is not HookWord for h in self.hooks)
                or tuple((h.address, h.original) for h in self.hooks) != ORIGINAL_HOOKS
                or self.guest_heap_bytes != GUEST_HEAP_BYTES
                or type(self.guest_heap_bytes) is not int
                or any(type(n) is not int or n % 64 for n in
                       (self.arena_base, self.bootstrap_base))
                or not 0x100000 <= self.arena_base
                or self.arena_base + GUEST_HEAP_BYTES > 0x2000000
                or not 0x100000 <= self.bootstrap_base
                or self.bootstrap_base + 1024 > 0x2000000
                or not (self.bootstrap_base + 1024 <= self.arena_base
                        or self.arena_base + GUEST_HEAP_BYTES <= self.bootstrap_base)):
            raise ValueError('unverified native image, original hooks or arenas')


@dataclass(frozen=True)
class AtomicCapabilities:
    protocol: str
    exclusive_ee_cpu: bool
    controlled_iop_boundary: bool
    coherent_ee_instruction_cache: bool
    authenticated_vm_epoch: bool
    native_guest_allocation: bool
    guest_owned_commit: bool
    compare_original_hooks: bool
    uncertain_result_quarantine: bool

    def approved(self):
        # Advertisements are not proof. The implementation must be audited.
        return (type(self) is AtomicCapabilities and self.protocol == PROTOCOL
                and all(getattr(self, key) is True for key in MANDATORY))


@dataclass(frozen=True)
class AtomicInstallReceipt:
    vm: VmIdentity
    generation: int
    payload_sha256: str
    applied_hooks: int
    guest_arena_base: int
    bootstrap_retired: bool
    guest_worker_active: bool
    vm_epoch_unchanged: bool
    ee_cache_coherent: bool
    iop_boundary_held: bool

    def proves(self, intent):
        return (type(self) is AtomicInstallReceipt
                and self.vm == intent.vm
                and self.generation == intent.generation
                and self.payload_sha256 == intent.expected_sha256
                and type(self.applied_hooks) is int
                and self.applied_hooks == len(ORIGINAL_HOOKS)
                and type(self.guest_arena_base) is int
                and self.guest_arena_base == intent.arena_base
                and all(getattr(self, key) is True for key in (
                    'bootstrap_retired', 'guest_worker_active',
                    'vm_epoch_unchanged', 'ee_cache_coherent',
                    'iop_boundary_held')))


class AtomicEmulatorInstaller(ABC):
    """Must enforce ALL safety properties inside the emulator, not in Python.

    The provider must exclusively pin EE, IOP, JIT and savestate/reset epoch,
    verify guest-native allocations and 14 original instructions, stage the
    reviewed relocatable payload, invoke guest-owned commit/retirement and
    verify every postcondition. Indeterminate results must be quarantined.
    Existing PCSX2 PINE does not implement this service.
    """
    @abstractmethod
    def capabilities(self):
        raise NotImplementedError

    @abstractmethod
    def transact(self, intent):
        raise NotImplementedError


class InstallationCoordinator:
    """One-shot host ledger, with NO raw PINE executable-write fallback."""

    def __init__(self):
        self._attempted_processes = set()
        self._used_generations = set()
        self._unknown_processes = set()

    def status(self, vm):
        if type(vm) is not VmIdentity:
            raise ValueError('verified VM identity required')
        if vm.process_key in self._unknown_processes:
            return 'uncertain-restart-required'
        if vm.process_key in self._attempted_processes:
            return 'attempted-restart-required'
        return 'unattempted'

    def install(self, intent, backend, *, operator_authorized=False):
        if type(intent) is not InstallIntent:
            raise ValueError('exact reviewed GT3 install intent required')
        if operator_authorized is not True:
            raise InstallationUnavailable('explicit installation authorization required')
        if not isinstance(backend, AtomicEmulatorInstaller):
            raise InstallationUnavailable('stock PINE lacks atomic guest execution boundary')
        process = intent.vm.process_key
        if (process in self._attempted_processes
                or intent.generation in self._used_generations):
            raise InstallationUnavailable('fresh process and guest generation required')
        try:
            capabilities = backend.capabilities()
        except Exception as exc:
            raise InstallationUnavailable('emulator capabilities unavailable') from exc
        if type(capabilities) is not AtomicCapabilities or not capabilities.approved():
            raise InstallationUnavailable('emulator lacks required atomic guarantees')
        # Burn both identities BEFORE any potentially irreversible action.
        self._attempted_processes.add(process)
        self._used_generations.add(intent.generation)
        try:
            receipt = backend.transact(intent)  # single emulator-side action
        except BaseException as exc:
            self._unknown_processes.add(process)
            raise InstallationUncertain('native transaction uncertain; restart VM') from exc
        if type(receipt) is not AtomicInstallReceipt or not receipt.proves(intent):
            self._unknown_processes.add(process)
            raise InstallationUncertain('native receipt mismatch; restart VM')
        return receipt
