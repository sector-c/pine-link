"""Single-game selection policy; metadata selection is not write admission."""
from dataclasses import dataclass, field
import math
from engines.contract import capabilities_for


@dataclass(frozen=True)
class ProtocolChoice:
    identity: tuple
    id: str
    engine: str
    nodes: int
    title: str = field(compare=False)
    reader: object = field(default=None, compare=False)

    @property
    def capabilities(self):
        return capabilities_for(self.engine, self.nodes)

    @property
    def observation_only(self):
        return len(self.identity) == 4 and self.identity[0] == 'arcade'

    @classmethod
    def from_arcade(cls, profile, *, reader=None):
        return cls(('arcade', profile.serial, profile.id, profile.elf_sha256),
                   profile.id, profile.observer_engine, 2, profile.title, reader)

    @classmethod
    def from_profile(cls, profile):
        return cls(profile.identity, profile.id, profile.engine, profile.nodes,
                   profile.title, getattr(profile, 'reader', None))


@dataclass(frozen=True)
class ArbitrationState:
    selected: ProtocolChoice | None
    generation: int
    suppressed_identity: tuple | None
    empty_since: float | None
    blocked: bool


class ProtocolArbiter:
    def __init__(self, grace=5.0):
        if not math.isfinite(grace) or grace < 0:
            raise ValueError('finite nonnegative protocol release grace required')
        self.grace = grace
        self.selected = None
        self.generation = 0
        self.suppressed_identity = None
        self.empty_since = None
        self.blocked = False

    def snapshot(self):
        return ArbitrationState(self.selected, self.generation, self.suppressed_identity,
                                self.empty_since, self.blocked)

    def _change(self, choice):
        self.selected = choice
        self.empty_since = None
        self.generation += 1

    def update(self, candidates, present, *, busy, uncertain, now):
        """Candidates are (logical slot, validated profile choice) pairs."""
        events = []
        if uncertain:
            if not self.blocked:
                self.blocked = True
                events.append(('protocol_switch_blocked', 'cleanup unconfirmed'))
            return tuple(events)
        if self.blocked or busy:
            self.empty_since = None
            return ()
        if self.suppressed_identity not in present:
            self.suppressed_identity = None
        if self.selected is not None:
            if self.selected.identity in present:
                self.empty_since = None
                # Reader permissions are security-sensitive metadata, not a
                # different multiplayer protocol identity. Update the chosen
                # policy when the registry changes, and bump the generation
                # so attached reader supervisors can detach immediately.
                for _, choice in sorted(candidates, key=lambda row: row[0]):
                    if choice.identity == self.selected.identity:
                        if choice.reader != self.selected.reader:
                            self._change(choice)
                            events.append(('protocol_permission_changed', choice.id))
                        break
                return tuple(events)
            if self.empty_since is None:
                self.empty_since = now
            if now - self.empty_since < self.grace:
                return ()
            old = self.selected
            self._change(None)
            events.append(('protocol_released', old.id))
        for _, choice in sorted(candidates, key=lambda row: row[0]):
            if choice.identity != self.suppressed_identity:
                self._change(choice)
                self.suppressed_identity = None
                events.append(('protocol_selected', choice.id))
                break
        return tuple(events)

    def reset(self, *, uncertain=False):
        if uncertain or self.blocked:
            self.blocked = True
            return (('protocol_reset_blocked', 'cleanup unconfirmed'),)
        old = self.selected
        self.suppressed_identity = old.identity if old is not None else None
        self._change(None)
        return (('protocol_reset', old.id if old is not None else ''),)
