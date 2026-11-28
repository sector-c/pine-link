"""Observed node identity; process evidence is not guest authorization."""
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ProcessIdentity:
    pid: int
    start_ticks: int
    boot_id: str


def process_identity(pid):
    if type(pid) is not int or pid <= 0:
        return None
    try:
        boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        fields = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()
        if not boot or fields[0] in ('Z', 'X', 'x'):
            return None
        return ProcessIdentity(pid, int(fields[19]), boot)
    except (OSError, ValueError, IndexError):
        return None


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
