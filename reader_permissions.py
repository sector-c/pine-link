"""Strict, data-only per-protocol permissions for external reader adapters.

A ``.protocol`` flag is a necessary declaration, never sufficient authority
for guest-memory writes. Each writing adapter must also be compiled into this
allowlist for one or more independently qualified *exact* guest identities.
The hub only launches an explicitly opted-in, selected and verified adapter.
"""
from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True)
class ReaderPermission:
    enabled: bool
    adapter: str
    guest_memory_writes: bool


@dataclass(frozen=True)
class ReaderAdapter:
    adapter: str
    identities: frozenset
    engine: str
    discovery_match: str
    bridge_module: str


# Fixed, fingerprinted EX/JP arcade profiles only. The writer independently
# verifies the selected revision and uses revision-specific EE code fingerprints.
# No arbitrary `.protocol` file may create an unreviewed guest writer.
READER_ADAPTERS = MappingProxyType({
    'sanwa_c1231lr': ReaderAdapter(
        adapter='sanwa_c1231lr',
        identities=frozenset({
            ('arcade', 'nm00021', 'cobra.ex',
             '61876aaebfd02ad8793ac9b887ee01432d91e8f47c896d5e50e8678fa8f34e89'),
            ('arcade', 'nm00021', 'cobra.jp',
             '1ff83980f604e51e3ededc036f7006bc17c60a3a6c2da18b5cc438e75af04e39'),
        }),
        engine='system2x6-observe-v1',
        discovery_match='observation-only',
        bridge_module='research.loco.stock_uart_bridge_owner',
    ),
})


def parse_reader_permission(declaration, *, identity, engine):
    """Parse a writer-capability flag against the verified adapter catalogue.

    Missing declaration means no reader. A disabled declaration is allowed,
    but never makes an unknown adapter writable. Unknown keys, unknown adapter
    names and incorrect types are rejected instead of silently widened.
    """
    if declaration is None:
        return None
    if not isinstance(declaration, dict) or set(declaration) != {'reader'}:
        raise ValueError('peripherals: only the reader declaration is supported')
    r = declaration['reader']
    if not isinstance(r, dict) or set(r) != {'enabled', 'adapter', 'guest_memory_writes'}:
        raise ValueError('reader: required keys are enabled, adapter, guest_memory_writes')
    if type(r['enabled']) is not bool or type(r['guest_memory_writes']) is not bool:
        raise ValueError('reader permission flags must be booleans')
    adapter = r['adapter']
    if not isinstance(adapter, str) or adapter not in READER_ADAPTERS:
        raise ValueError('unregistered reader adapter')
    if r['enabled'] != r['guest_memory_writes']:
        raise ValueError('reader activation and guest_memory_writes must both be enabled or disabled')
    spec = READER_ADAPTERS[adapter]
    if r['enabled'] and (identity not in spec.identities or engine != spec.engine):
        raise ValueError('reader adapter is not qualified for this exact game revision')
    return ReaderPermission(r['enabled'], adapter, r['guest_memory_writes'])


def authorized_reader(choice):
    """Return a reviewed adapter only for an authorized, exact selection."""
    if choice is None:
        return None
    reader = getattr(choice, 'reader', None)
    if (not isinstance(reader, ReaderPermission) or not reader.enabled or
            not reader.guest_memory_writes):
        return None
    spec = READER_ADAPTERS.get(reader.adapter)
    if spec is None or choice.identity not in spec.identities or choice.engine != spec.engine:
        return None
    return spec
