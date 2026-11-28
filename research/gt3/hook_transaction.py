"""GT3 US 1.10 original SIF site transaction for a DISPOSABLE paused guest.

No automatic PINE writes, resume, allocation, or native free. Caller must hold
an independently verified PCSX2 VM pause, own the already-built guest arena,
and explicitly opt into install(). Readback alone does not guarantee EE JIT
cache coherence. Research infrastructure, NOT a production installer.
"""
from dataclasses import dataclass
from enum import Enum
from research.gt3.hook_audit import _jal, RPC_TARGETS, AuditRejected
from research.gt3.sif_passthrough import CALL_SITES, CHECK_SITES

IDENTITY = ('pbpx-95503', '8aa991b0', '1.10')
DRIVER_START, DRIVER_END = 0x0026e800, 0x0026ed00


@dataclass(frozen=True)
class Site:
    address: int
    original: int
    replacement: int
    kind: str

    def __post_init__(self):
        if (type(self.address) is not int or self.address % 4
                or not DRIVER_START <= self.address < DRIVER_END
                or self.kind not in ('rpc_call', 'rpc_check')
                or type(self.original) is not int or type(self.replacement) is not int
                or self.original != _jal(RPC_TARGETS[self.kind], self.address)
                or self.replacement & 0xfc000000 != 0x0c000000
                or self.replacement == self.original):
            raise AuditRejected('unsupported GT3 SIF site or replacement')


class Phase(str, Enum):
    NEW = 'new'
    VALIDATED = 'validated'
    PATCHED = 'patched'
    RESTORED = 'restored'
    FAULTED = 'faulted'


def checked_sites(hook_rows):
    """Verify exact eleven targets and scope independently of guest memory."""
    if type(hook_rows) not in (list, tuple) or len(hook_rows) != 11:
        raise AuditRejected('exactly eleven GT3 driver sites required')
    sites = []
    for row in hook_rows:
        if type(row) is not dict or not {'address', 'original', 'proposed', 'symbol'} <= row.keys():
            raise AuditRejected('malformed hook proposal')
        try:
            sites.append(Site(int(row['address'], 16), int(row['original'], 16),
                              int(row['proposed'], 16), row['symbol']))
        except (TypeError, ValueError) as exc:
            raise AuditRejected('malformed hook instruction') from exc
    if len({s.address for s in sites}) != 11:
        raise AuditRejected('repeated GT3 driver site')
    if ({s.address for s in sites if s.kind == 'rpc_call'} != set(CALL_SITES)
            or {s.address for s in sites if s.kind == 'rpc_check'} != set(CHECK_SITES)):
        raise AuditRejected('incorrect exact GT3 1.10 driver RPC scope')
    return tuple(sites)


class HookTransaction:
    """Strict paused-memory transaction. All eleven original SIF sites only.

    pine.info() must return (identity, 1) for a PAUSED VM; words(addrs)
    returns u32 values. write_words([(address, word),...]) is invoked only by
    explicit install/restore. On uncertain writes session remains faulted;
    caller must keep VM paused or terminate it.
    """
    def __init__(self, pine, sites):
        self.pine = pine
        self.sites = checked_sites(sites)
        self.phase = Phase.NEW
        self.touched = False

    def _paused(self):
        if self.pine.info() != (IDENTITY, 1):
            raise RuntimeError('GT3 US 1.10 VM must be paused at a verified boundary')

    def _snapshot(self):
        self._paused()
        addresses = tuple(s.address for s in self.sites)
        words = tuple(self.pine.words(addresses))
        if len(words) != 11:
            raise RuntimeError('short or torn GT3 instruction snapshot')
        return words

    def preflight(self):
        if self.phase != Phase.NEW:
            raise RuntimeError('preflight called outside NEW state')
        expected = tuple(s.original for s in self.sites)
        try:
            if self._snapshot() != expected or self._snapshot() != expected:
                raise RuntimeError('one or more original GT3 call instructions differ')
        except BaseException:
            self.phase = Phase.FAULTED
            raise
        self.phase = Phase.VALIDATED

    def install(self, *, disposable_research_confirmed=False):
        if self.phase != Phase.VALIDATED or disposable_research_confirmed is not True:
            raise RuntimeError('explicit disposable research authorization and preflight required')
        try:
            self._paused()
            self.touched = True
            for site in self.sites:
                self.pine.write_words([(site.address, site.replacement)])
                self._paused()
                if self.pine.words((site.address,)) != (site.replacement,):
                    raise RuntimeError(f'GT3 hook 0x{site.address:08x} failed readback')
            if self._snapshot() != tuple(s.replacement for s in self.sites):
                raise RuntimeError('GT3 hook batch mismatch')
        except BaseException:
            self.phase = Phase.FAULTED
            raise
        self.phase = Phase.PATCHED

    def restore(self):
        if not self.touched or self.phase not in (Phase.PATCHED, Phase.FAULTED):
            raise RuntimeError('nothing safely identified to restore')
        try:
            self._paused()
            current = self._snapshot()
            for site, value in zip(self.sites, current):
                if value not in (site.original, site.replacement):
                    raise RuntimeError(f'unknown live GT3 hook at {site.address:#x}')
            for site, value in reversed(tuple(zip(self.sites, current))):
                if value == site.replacement:
                    self.pine.write_words([(site.address, site.original)])
                    self._paused()
            expected = tuple(s.original for s in self.sites)
            if self._snapshot() != expected or self._snapshot() != expected:
                raise RuntimeError('GT3 original instructions not readback-verified')
        except BaseException:
            self.phase = Phase.FAULTED
            raise
        self.phase = Phase.RESTORED
        # No implicit JIT synchronization, worker proof, native free or resume.
