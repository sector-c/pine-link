"""Observed node identity; process evidence is not guest authorization."""
from dataclasses import dataclass
from pathlib import Path


from platforms.process import ProcessIdentity
from platforms import get_backend

def process_identity(pid):
    return get_backend().process_identity(pid)


@dataclass(frozen=True)
class NodeToken:
    slot: int
    generation: int
    connection_epoch: int | None
    process: ProcessIdentity | None


def lifecycle(info, match, session, quarantined, issue):
    if quarantined:
        return 'faulted'
    if session:
        return 'active'
    if issue:
        return 'faulted'
    if info is None:
        return 'offline'
    if info[1] not in (0, 1):
        return 'waiting-vm'
    if match == 'fingerprint-pending':
        return 'waiting-fingerprint'
    if match == 'observation-only':
        return 'observation-only'
    if match == 'unmatched':
        return 'unsupported'
    if match == 'managed-only':
        return 'pending-admission'
    if match == 'recognized':
        return 'identified'
    return 'detected'
