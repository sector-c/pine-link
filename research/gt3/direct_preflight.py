"""Non-owning GT3 adapter preparation diagnostic; never installs an adapter.

Requires a user-paused, original, initialized local GT3 VM. The existing
adapter is built/audited locally, and candidate heap and hook observations are
revalidated. No plan, executable bytes or guest-write interface escapes.
"""
import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import struct
import subprocess

from pine_sol import Pine
from platforms.linux import LinuxBackend
from research.gt3.adapter_preparation import _preflight, _original, build_late_guest
from research.gt3.direct_attachment import _Pinned, _observe, DirectRejected
from research.gt3.native_heap_general import prepare_general
from research.gt3.native_boundary import observe_boundary
from research.gt3.paused_pfim_bridge import verified_pfim_entry


@dataclass(frozen=True)
class PreparationReport:
    endpoint: str
    pid: int
    state: str
    arena_bytes: int
    code_bytes: int
    code_sha256: str
    hook_count: int
    native_sif_state: str
    original_pfwe_registered: bool
    native_clients_bound: bool
    heap_revalidated: bool = True
    continuous_pause_proven: bool = False
    cache_coherency_proven: bool = False
    installation_allowed: bool = False


def prepare_observed(peer, *, builder=build_late_guest):
    """Only a read-only pinned peer is used; observations never grant writes."""
    before = _observe(peer)
    if before.vm_status != 1 or before.state != 'prelink-candidate':
        raise DirectRejected('requires paused original prelink candidate')
    stock = json.loads(Path(__file__).with_name('native-patch-plan.json').read_text())
    plan = _preflight(peer, stock, builder)
    verified_pfim_entry(plan.elf, plan.code, base=plan.allocation.base,
                        mailbox=plan.allocation.base + 0x1000)
    if len(plan.hooks) != 14:
        raise DirectRejected('incomplete adapter audit')
    if prepare_general(peer) != plan.allocation:
        raise DirectRejected('candidate heap changed during preparation')
    _original(peer, plan.hooks)
    after = _observe(peer)
    if after != before:
        raise DirectRejected('native prelink observation changed during preparation')
    boundary = observe_boundary(peer)
    if not boundary.sample_consistent or boundary.native_state != before.state:
        raise DirectRejected('native SIF observation changed during preparation')
    return PreparationReport(peer.endpoint, peer.pid, 'prepared-observation',
                             0x8000, len(plan.code), hashlib.sha256(plan.code).hexdigest(),
                             len(plan.hooks), boundary.sif_state,
                             boundary.original_pfwe_registered, boundary.native_clients_bound)


def check_endpoint(endpoint, *, backend=None, factory=Pine, builder=build_late_guest):
    """Own only a short-lived local Unix IPC client; never own the VM."""
    path = Path(endpoint)
    if not path.is_absolute() or path.is_symlink():
        raise DirectRejected('absolute local Unix socket required')
    backend = LinuxBackend() if backend is None else backend
    peer = _Pinned(str(path.resolve()), backend, factory)
    try:
        return prepare_observed(peer, builder=builder)
    finally:
        peer.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('endpoint', help='absolute local Unix PINE socket path')
    args = parser.parse_args(argv)
    try:
        report = check_endpoint(args.endpoint)
    except (OSError, EOFError, RuntimeError, ValueError, struct.error,
            subprocess.SubprocessError) as exc:
        print(json.dumps({'rejected': str(exc), 'installation_allowed': False}))
        return 2
    print(json.dumps(asdict(report), sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
