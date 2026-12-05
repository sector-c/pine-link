"""Trusted engine capabilities and owner-thread session driver contract.

Discovery and capability declarations are not authorization to attach or write.
"""
from dataclasses import dataclass, asdict
from types import MappingProxyType
from typing import Protocol


class SessionDriver(Protocol):
    """Bounded owner-thread poll; close must confirm cleanup or raise."""
    def poll(self, clients: tuple) -> bool: ...
    def close(self, clients: tuple) -> None: ...


def valid_driver(driver):
    return all(callable(getattr(driver, method, None)) for method in ('poll', 'close'))


@dataclass(frozen=True)
class EngineCapabilities:
    min_nodes: int
    max_nodes: int
    attachment: str
    lifecycle: str
    membership: str
    independent_staging: bool = False

    def supports_size(self, count):
        return type(count) is int and self.min_nodes <= count <= self.max_nodes


ENGINES = MappingProxyType({
    'ee-ring-relay-v1': EngineCapabilities(2, 2, 'legacy-auto-pair', 'fixed-pair', 'fixed'),
    'ee-ss2-ring-relay-v1': EngineCapabilities(2, 2, 'legacy-auto-pair', 'fixed-pair', 'fixed'),
    'gt3-pine-relay-v1': EngineCapabilities(2, 2, 'legacy-auto-pair', 'fixed-pair', 'fixed'),
    'system246-tc3-ring-relay-v1': EngineCapabilities(2, 2, 'explicit-pair', 'fixed-pair', 'fixed'),
    'system246-ilsock-relay-v1': EngineCapabilities(2, 2, 'explicit-pair', 'fixed-pair', 'fixed'),
    'system256-t5dr-live-relay-v1': EngineCapabilities(2, 2, 'explicit-pair', 'fixed-pair', 'fixed'),
    'system2x6-observe-v1': EngineCapabilities(2, 2, 'observation-only', 'managed-observation', 'fixed'),
})


def capabilities_for(engine, nodes):
    if not isinstance(engine, str) or engine not in ENGINES:
        raise ValueError('unsupported engine capability')
    cap = ENGINES[engine]
    if not cap.supports_size(nodes):
        raise ValueError('protocol capacity outside engine limits')
    # A profile may narrow its engine's maximum, never broaden it.
    return EngineCapabilities(cap.min_nodes, nodes, cap.attachment, cap.lifecycle,
                              cap.membership, cap.independent_staging)


def validate_declaration(engine, nodes, declaration):
    expected = asdict(capabilities_for(engine, nodes))
    if (not isinstance(declaration, dict) or set(declaration) != set(expected)
            or any(type(declaration[k]) is not type(v) or declaration[k] != v
                   for k, v in expected.items())):
        raise ValueError('capabilities contradict trusted engine policy')
