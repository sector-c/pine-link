"""Session-local IEEE 1394 physical node allocation (no guest memory access)."""
import os
from dataclasses import dataclass

MAX_NODES = 63  # 63 is the broadcast physical ID, not an allocatable node.


def endpoint_key(endpoint):
    endpoint = str(endpoint)
    if endpoint.isdecimal():
        port = int(endpoint)
        if not 1 <= port <= 65535:
            raise ValueError('Invalid TCP port')
        return ('tcp', port)
    return ('unix', os.path.realpath(endpoint))


@dataclass(frozen=True)
class VirtualNode:
    endpoint: str
    physical_id: int

    @property
    def bus_address(self):
        # Local bus ID (0x3ff); this is a virtual address, not a hardware claim.
        return 0xFFC0 | self.physical_id


@dataclass(frozen=True)
class VirtualBus:
    nodes: tuple

    @classmethod
    def allocate(cls, endpoints, *, first_node=0, ids=None):
        endpoints = tuple(str(e) for e in endpoints)
        if not 1 <= len(endpoints) <= MAX_NODES:
            raise ValueError('Virtual bus requires 1..63 endpoints')
        if len(set(map(endpoint_key, endpoints))) != len(endpoints):
            raise ValueError('Duplicate virtual bus endpoint')
        if ids is None:
            if type(first_node) is not int:
                raise ValueError('Invalid first node')
            ids = range(first_node, first_node + len(endpoints))
        ids = tuple(ids)
        if len(ids) != len(endpoints) or any(type(i) is not int or not 0 <= i < MAX_NODES for i in ids) or len(set(ids)) != len(ids):
            raise ValueError('Node IDs must be unique integers in 0..62, one per endpoint')
        return cls(tuple(VirtualNode(e, i) for e, i in zip(endpoints, ids)))

    def peers(self, node):
        if node not in self.nodes:
            raise ValueError('Node is not attached to this bus')
        return tuple(n for n in self.nodes if n != node)
