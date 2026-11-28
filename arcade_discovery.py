"""Automatic arcade routing: default read-only; explicit experimental relay factory."""
import struct
from dataclasses import dataclass
from virtual_nodes import endpoint_key
from arcade_profiles import ArcadeProfile, ee_address, identify, is_arcade
from engines.system2x6_observe import ArcadeObserver
from engines.system2x6_frame_relay import FrameRelay, ENGINE as FRAME_ENGINE


@dataclass(frozen=True)
class ArcadeDecision:
    profile: ArcadeProfile | None
    order: tuple
    message: str

    @property
    def engine(self):
        return self.profile.observer_engine if self.profile else None


def select_arcade_pair(a, b, ia, ib):
    """None means retail path; every arcade candidate is handled here, even on failure."""
    if not (is_arcade(ia) or is_arcade(ib)):
        return None
    def reject(message):
        return ArcadeDecision(None, (), message + '; no writes')
    if ia is None or ib is None:
        return reject('Waiting for both arcade endpoints')
    if not (is_arcade(ia) and is_arcade(ib)) or ia[0] != ib[0]:
        return reject('Arcade game/metadata mismatch')
    try:
        if endpoint_key(a.endpoint) == endpoint_key(b.endpoint):
            return reject('Duplicate endpoints')
        pa, pb = identify(a, ia), identify(b, ib)
        if pa != pb:
            return reject(f'Arcade executable revision mismatch: {pa.id} vs {pb.id}')
        roles = tuple(p.read(ee_address(pa.selector)) for p in (a,b))
        if a.info() != ia or b.info() != ib:
            return reject('Arcade identity/status changed')
        if sorted(roles) != [0,1]:
            return reject(f'Arcade cabinet IDs not complementary: {roles}')
        order = (roles.index(0), roles.index(1))
        return ArcadeDecision(pa, order, 'Compatible arcade pair; read-only observation')
    except (OSError, EOFError, RuntimeError, ValueError, struct.error) as exc:
        return reject(f'Arcade discovery pending: {exc}')


def observe_pair(a, b, decision, engine_factory=ArcadeObserver):
    """Select and sample the revision-aware observer in native PCB order."""
    if decision is None or decision.profile is None:
        raise RuntimeError('no identified arcade pair')
    observer = engine_factory(decision.profile)
    endpoints = (a,b)
    rows = tuple(observer.sample(endpoints[i]) for i in decision.order)
    if tuple(row['selector'] for row in rows) != (0,1):
        raise RuntimeError('cabinet roles changed during observation')
    if rows[0]['identity'] != rows[1]['identity']:
        raise RuntimeError('arcade metadata changed during observation')
    return rows


def open_experimental_relay(a, b):
    """Explicit opt-in factory; selects and preflights, never writes or steps itself.

    Caller must supply a qualified paused frame driver and independent disposable
    checkpoints. Callback indices follow relay.clients, in PCB1/PCB2 order.
    """
    decision = select_arcade_pair(a, b, a.info(), b.info())
    if decision is None or decision.profile is None:
        raise RuntimeError(decision.message if decision else 'not an arcade pair')
    if decision.profile.relay_engine != FRAME_ENGINE:
        raise RuntimeError('no qualified experimental relay for this arcade revision')
    endpoints = (a,b)
    relay = FrameRelay(tuple(endpoints[i] for i in decision.order))
    relay.inspect_pair()  # Checks paused state, original role bits, buffers and code.
    return relay
