"""Generation-scoped GT3 topology model. No PINE or native guest operations.

Rebuild the existing fixed-membership RpcBus at an explicitly selected model
lobby boundary. This is not a native bus-reset or live hot-plug implementation.
"""
from dataclasses import dataclass
from uuid import uuid4

from engines.ee_rpc_relay import NODES, RpcBus
from .node import NodeToken


class StaleTopology(RuntimeError):
    pass


@dataclass(frozen=True)
class Route:
    scope: str
    generation: int
    node: NodeToken


@dataclass(frozen=True)
class Member:
    route: Route
    guid: bytes


@dataclass(frozen=True)
class Delivery:
    route: Route
    item: object


@dataclass(frozen=True)
class CancelledRequest:
    route: Route
    request_id: int


@dataclass(frozen=True)
class Transition:
    previous_generation: int
    generation: int
    members: tuple
    reset_required: tuple
    cancelled: tuple


class DynamicRpcBus:
    """Single-owner model; all routed operations require a current Route.

    Zero or one member is idle. Membership is locked for a model race.
    A departure during a locked race must abort the whole model generation.
    The caller must validate real guest boundaries independently.
    """
    def __init__(self, *, timeout=3.0, clock=None):
        if not 0 < timeout <= 60:
            raise ValueError('invalid bounded RPC timeout')
        self._scope = uuid4().hex
        self._next_guid = 1
        self._generation = 0
        self._members = ()
        self._latest = {}
        self._bus = None
        self._locked = False
        self._timeout = timeout
        self._clock = clock

    @property
    def generation(self):
        return self._generation

    @property
    def members(self):
        return self._members

    @property
    def locked(self):
        return self._locked

    @property
    def logical_mask(self):
        return sum(1 << (m.route.node.slot - 1) for m in self._members)

    def is_current(self, route):
        return isinstance(route, Route) and any(m.route == route for m in self._members)

    def _index(self, route):
        if not self.is_current(route):
            raise StaleTopology('stale or foreign topology route')
        return next(i for i, m in enumerate(self._members) if m.route == route)

    def _active_index(self, route):
        i = self._index(route)
        if self._bus is None:
            raise RuntimeError('at least two members required for RPC')
        return i

    def _replace(self, nodes):
        nodes = tuple(nodes)
        if (len(nodes) > NODES or any(not isinstance(n, NodeToken) or
                type(n.slot) is not int or not 1 <= n.slot <= NODES or
                type(n.generation) is not int or n.generation <= 0 for n in nodes)):
            raise ValueError('invalid topology nodes')
        if len({n.slot for n in nodes}) != len(nodes):
            raise ValueError('duplicate logical slot')
        processes = [n.process for n in nodes if n.process is not None]
        if len(set(processes)) != len(processes):
            raise ValueError('duplicate observed process')
        for node in nodes:
            last = self._latest.get(node.slot)
            if last is not None and (node.generation < last.generation or
                    (node.generation == last.generation and node != last)):
                raise StaleTopology('stale node observation')
        nodes = tuple(sorted(nodes, key=lambda n: n.slot))
        previous = self._generation
        if nodes == tuple(m.route.node for m in self._members):
            return Transition(previous, previous, self._members, (), ())
        old = {m.route.node: m.guid for m in self._members}
        serial = self._next_guid
        members = []
        for node in nodes:
            guid = old.get(node)
            if guid is None:
                guid = serial.to_bytes(8, 'big')
                serial += 1
            members.append(Member(Route(self._scope, previous + 1, node), guid))
        members = tuple(members)
        kwargs = {'timeout': self._timeout}
        if self._clock is not None:
            kwargs['clock'] = self._clock
        bus = RpcBus(tuple(m.guid for m in members), **kwargs) if len(members) >= 2 else None
        cancelled = ()
        if self._bus is not None:
            cancelled = tuple(CancelledRequest(m.route, rid)
                              for m, p in zip(self._members, self._bus.peers)
                              for rid in sorted(p.outstanding))
            self._bus.close()
        self._members, self._bus = members, bus
        self._next_guid = serial
        self._latest.update((node.slot, node) for node in nodes)
        self._generation = previous + 1
        # These are host-level notices, not native RESET callbacks.
        reset_required = tuple(m.route for m in members if m.route.node in old)
        return Transition(previous, self._generation, members, reset_required, cancelled)

    def reconfigure(self, nodes):
        if self._locked:
            raise RuntimeError('race membership locked')
        return self._replace(nodes)

    def register(self, node):
        return self.reconfigure(tuple(m.route.node for m in self._members) + (node,))

    def remove(self, route):
        self._index(route)
        return self.reconfigure(m.route.node for m in self._members if m.route != route)

    def lock_race(self):
        if self._bus is None:
            raise RuntimeError('at least two members required for race')
        self._locked = True

    def open_lobby(self):
        """Caller declares a model boundary; not evidence of a native lobby."""
        self._locked = False

    def abort(self):
        """Invalidate the whole model session, including a locked race."""
        transition = self._replace(())
        self._locked = False
        return transition

    def topology(self, route):
        i = self._active_index(route)
        return self._bus.topology(i)

    def submit(self, route, request_id, service, value, payload=b''):
        i = self._active_index(route)
        self._bus.submit(i, request_id, service, value, payload)

    def callbacks(self, route):
        i = self._active_index(route)
        return tuple(Delivery(route, item) for item in self._bus.callbacks(i))

    def completions(self, route):
        i = self._active_index(route)
        return tuple(Delivery(route, item) for item in self._bus.completions(i))

    def tick(self):
        if self._bus is not None:
            self._bus.tick()
