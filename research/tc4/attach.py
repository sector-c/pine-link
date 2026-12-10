"""TC4 attach flow: hook a running TC4 between code load and networking.

Used by research.native_attach (START_NATIVE.cmd). Works from memory, not
the ELF file, so setups that boot the loader (elf=boot.elf, which reads
TC4LOAD from the hard-drive image) are covered. On Linux TC4 loads its code
about 0.2 s after boot and starts networking at about 8 s.
"""
import hashlib
import struct

from research.cobra_runtime_trial import AttachFailed
from .fileless_entry import ANCHORS, ANCHOR_WORDS, COLD_WORDS, IDENTITY
from .live_rpc_handoff import (RING, RING_BYTES, RING_MAGIC, RING_MARGIN, Peer, Rings,
                               NONBLOCKING_MARK)
from .stage_rpc_handoff import ENTRY, END

SERIAL = 'nm00032'
# SHA-256 of the original 624-byte LIBNET RPC routine at ENTRY (TC4LOAD,
# NM00032 and NM00032U share it). The bytes themselves are not shipped.
ORIGINAL_SHA256 = '04aa43f0c6f8e0fcdf0ce6adb191860272b1678acd90ddf56f97181393179ea1'


def loaded(client):
    return client.words(ANCHORS) == ANCHOR_WORDS


def original(client):
    return hashlib.sha256(client.block(ENTRY, END-ENTRY)).hexdigest() == ORIGINAL_SHA256


def install_running(client, pid, shim, role):
    """Rings first (magic word last), then the shim; checked again after."""
    tag = f'PCB{role+1}'
    snapshot = client.connection_snapshot()
    generation = _generation(pid)
    if snapshot is None or snapshot[1] != pid or generation is None:
        raise AttachFailed(2, f'{tag}: emulator process could not be identified')
    if not 0 < len(shim) <= END-ENTRY or len(shim) % 4 or NONBLOCKING_MARK not in shim:
        raise AttachFailed(2, f'{tag}: invalid nonblocking shim')
    client.pin_connection(snapshot[0])

    def check_lease():
        if (_generation(pid) != generation or not client.connection_is_pinned(snapshot[0])
                or client.connection_snapshot() != snapshot or client.info() != (IDENTITY, 0)):
            raise AttachFailed(2, f'{tag}: running VM or PINE lease changed')

    def check_original():
        check_lease()
        if not loaded(client) or not original(client):
            raise AttachFailed(2, f'{tag}: game code is not the expected original')
        if any(client.words(COLD_WORDS)):
            raise AttachFailed(1, f'{tag}: game networking already started')

    check_original()
    for base in range(RING-RING_MARGIN, RING+RING_BYTES+RING_MARGIN, 0x1000):
        if any(client.block(base, 0x1000)):
            raise AttachFailed(3, f'{tag}: ring area is not empty')
    ring = Rings(type('P', (), {'p': client})(), role)
    ring.install()
    # The running guest may have progressed while the rings were written.
    # Do not replace an RPC routine after networking has begun.
    check_original()
    client.write_words([(ENTRY+4*i, w) for i, (w,) in enumerate(struct.iter_unpack('<I', shim))])
    check_lease()
    if (not loaded(client) or client.block(ENTRY, len(shim)) != shim or any(client.words(COLD_WORDS))):
        raise AttachFailed(2, f'{tag}: hook did not verify after install')
    return Peer(client, pid, shim, installed_lease=(snapshot[0], generation))


def _generation(pid):
    from .live_rpc_handoff import process_identity
    return process_identity(pid)
