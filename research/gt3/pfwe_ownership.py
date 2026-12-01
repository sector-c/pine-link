"""Read-only evidence of PFWE registration after existing disposable staging.

A code-hook readback is not evidence of a changed native server descriptor.
This audit neither stages nor activates an adapter, and never authorizes
callback publication. Even an observed suppression target is not proof of
quiescence, cache coherency, or exclusive delivery.
"""
from dataclasses import dataclass
import json
from pathlib import Path
import struct

from research.gt3.adapter_preparation import InstallRejected
from research.gt3.build_guest import Arena, load_segment
from research.gt3.full_driver_plan import integration_plan
from research.gt3.hook_transaction import IDENTITY
from research.gt3.native_boundary import _CONTEXT, _FIELDS, _QUEUE, _SERVER, _ORIGINAL_PFWE, _PFWE
from research.gt3.reloc_hooks import guest_symbols


@dataclass(frozen=True)
class OwnershipObservation:
    registration: str
    consistent: bool
    registered_handler: int
    worker_not_started: bool
    activity_observed: bool
    suppression_observed: bool
    exclusive_delivery_proven: bool = False
    publication_allowed: bool = False


def inspect_staged(node):
    """Inspect only an already staged, paused research node.

    The caller retains the existing disposable containment. Do not resume,
    change a descriptor or publish events on the strength of this result.
    """
    node.verify_staged()
    plan = node.plan
    arena = Arena(plan.allocation.base, 0x8000)
    _, code = load_segment(plan.elf, arena)
    stock = json.loads(Path(__file__).with_name('native-patch-plan.json').read_text())
    manifest = integration_plan(plan.elf, stock, worker_entry='late-pfim')
    hooks = tuple((int(h['address'], 16), int(h['original'], 16), int(h['proposed'], 16))
                  for h in manifest['hooks'])
    if hooks != plan.hooks or code != plan.code:
        raise InstallRejected('staged adapter does not match audited manifest')
    target = guest_symbols(plan.elf)['native_ignore']
    off = target - arena.base
    # Existing no-op handler must be exactly return/zero-result, not merely
    # an ELF symbol with a promising name.
    if off < 0 or off + 8 > len(code) or code[off:off+8] != struct.pack('<II', 0x03e00008, 0x00001025):
        raise InstallRejected('unrecognized native suppression routine')
    p = node.peer
    addresses = tuple(_CONTEXT + offset for offset in _FIELDS.values())
    def sample():
        if p.info() != (IDENTITY, 1):
            raise InstallRejected('paused GT3 observation required')
        fields = p.words(addresses)
        worker = p.words(tuple(arena.mailbox + 0xb00 + i*4 for i in range(6)))
        if (len(fields) != len(addresses) or len(worker) != 6 or
                any(type(v) is not int or not 0 <= v <= 0xffffffff for v in (*fields, *worker))):
            raise InstallRejected('invalid native callback observation')
        return fields, worker
    before = sample()
    after = sample()
    node.verify_staged()
    f = dict(zip(_FIELDS, after[0]))
    consistent = before == after
    valid = (f['magic0'] == 0xac1dcafe and f['magic1'] == 0xdeadbeaf
             and f['server_id'] == _PFWE and f['recv_buffer'] == 0x004aaf40
             and f['server_buffer'] == f['recv_buffer']
             and f['server_queue'] == _QUEUE and f['queue_registered'] == _SERVER)
    activity = any(f[k] for k in ('queue_active', 'queue_pending', 'control_packet', 'frame_packet'))
    handler = f['server_handler']
    if not consistent:
        registration = 'changing'
    elif not valid:
        registration = 'unverified'
    elif handler == _ORIGINAL_PFWE:
        registration = 'original-handler-registered'
    elif handler == target:
        registration = 'suppression-handler-registered'
    else:
        registration = 'unexpected-handler-registered'
    return OwnershipObservation(registration, consistent, handler,
                                consistent and after[1] == (0,)*6, bool(activity),
                                registration == 'suppression-handler-registered')
