"""Automatic, read-only GT3 readiness observation on the common hub.

This coordinator never leases a gameplay session, writes guest memory, or
owns emulator processes. Only the selected original GT3 profile is sampled.
"""
from dataclasses import dataclass
import struct

from research.gt3.direct_attachment import Observation
from research.gt3.observe_stock import EXPECTED_IDENTITY


@dataclass(frozen=True)
class DirectGt3State:
    slot: int
    endpoint: str
    state: str
    detail: str = ''
    observation: Observation | None = None

    @property
    def installation_allowed(self):
        return False


class DirectGt3Observer:
    """Owner-thread observer; call after HubManager.tick().

    The latest sample is diagnostic evidence only, not a connection lease,
    installation authorization, or proof of a coherent native state.
    advance() emits changes rather than printing every sample.
    """
    def __init__(self, hub):
        self.hub = hub
        self._rows = {}
        self._keys = {}

    def snapshot(self):
        return tuple(self._rows.values())

    def advance(self):
        selection = self.hub.protocol_snapshot() if not self.hub.closed else None
        choice = selection.selected if selection is not None else None
        rows, keys, changes = {}, {}, []
        if (selection is not None and not selection.blocked and choice is not None
                and choice.identity == EXPECTED_IDENTITY
                and choice.engine == 'gt3-managed-v1'):
            for node in sorted(self.hub.snapshot(), key=lambda n: n.slot):
                if (node.info is None or node.info[0] != EXPECTED_IDENTITY
                        or node.protocol_relation != 'selected'):
                    continue
                if (node.session or node.quarantined or node.discovery_issue
                        or node.process_owned):
                    row = DirectGt3State(node.slot, node.endpoint, 'unavailable',
                                         'endpoint leased, faulted or managed')
                elif node.process is None or node.connection_epoch is None:
                    row = DirectGt3State(node.slot, node.endpoint, 'unverified',
                                         'verified Unix peer generation required')
                else:
                    try:
                        observation = self.hub.observe_gt3_direct(
                            node.endpoint, expected_token=node.token)
                        row = DirectGt3State(node.slot, node.endpoint,
                                             observation.state,
                                             'paused' if observation.vm_status == 1 else 'running',
                                             observation)
                    except (OSError, EOFError, RuntimeError, ValueError, struct.error) as exc:
                        row = DirectGt3State(node.slot, node.endpoint, 'rejected', str(exc))
                key = (selection.generation, node.token, row.state, row.detail)
                rows[node.slot], keys[node.slot] = row, key
                if self._keys.get(node.slot) != key:
                    changes.append(row)
        for slot, previous in self._rows.items():
            if slot not in rows:
                changes.append(DirectGt3State(slot, previous.endpoint, 'not-observed',
                                              'endpoint or protocol selection no longer available'))
        self._rows, self._keys = rows, keys
        return tuple(changes)
