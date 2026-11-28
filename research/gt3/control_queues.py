"""Read-only candidate snapshot of US 1.10 native control queues.

For diagnosing split ar/wait_other / ar/select_course. No transport replay,
input, membership authorization, or assumption of guest message consumption.
Layout from the G003 pdi1394_rpc reference and corroborated CORE instructions.
"""
from dataclasses import dataclass
import struct

from research.gt3.menu_observe import sample_menu
from research.gt3.observe_stock import EXPECTED_IDENTITY

BASE = 0x004AB268
POOL = BASE + 0x68
SIZE = 0x268
ANCHORS = {
    0x0026EFC0: 0x2631B2D0,  # node pool address low half
    0x0026EFD8: 0x2612B268,  # queue address low half
    0x0026F070: 0x3C14004B,
    0x0026F074: 0x2691B268,
    0x0026F080: 0x26230048,  # per-channel counts
    0x0026F098: 0x28620004,  # max four messages per channel
    0x0026F140: 0x2453B268,
    0x0026F248: 0x2451B268,
    0x0026F348: 0x2467B268,
    0x0026F3E0: 0x2446B268,
}
PAGES = {'ar/connect', 'ar/wait_other', 'ar/select_course', 'ar/top'}


@dataclass(frozen=True)
class ControlQueues:
    page: str
    channels: tuple
    free_count: int
    countdown: int


def decode_queues(raw):
    """Validate the entire bounded native TAILQ partition from one read.

    No guest pointer is dereferenced: all offsets are checked against the
    fixed 32-node pool in the supplied byte block. Reject torn structures.
    """
    if not isinstance(raw, bytes) or len(raw) != SIZE:
        raise ValueError('wrong native control queue block size')
    seen = set()
    lists = []
    counts = struct.unpack_from('<8I', raw, 0x48)
    for index in range(9):
        off = index * 8
        pointer, tail = struct.unpack_from('<II', raw, off)
        previous = BASE + off
        messages = []
        while pointer:
            if (pointer < POOL or pointer >= POOL + 32 * 16 or
                    (pointer - POOL) % 16 or pointer in seen):
                raise ValueError('invalid or repeated native queue node')
            seen.add(pointer)
            node = pointer - BASE
            nxt, prev = struct.unpack_from('<II', raw, node + 8)
            if prev != previous:
                raise ValueError('native queue backlink mismatch')
            messages.append(raw[node:node + 8].hex())
            previous = pointer + 8
            pointer = nxt
        if tail != previous:
            raise ValueError('native queue tail mismatch')
        if index and (len(messages) != counts[index-1] or len(messages) > 4):
            raise ValueError('native queue count mismatch')
        lists.append(tuple(messages))
    if len(seen) != 32:
        raise ValueError('native queue pool partition incomplete')
    return tuple(lists[1:]), len(lists[0])


def sample_control_queues(peer):
    """Owner-thread diagnostic; only for the already-pinned local GT3 peer."""
    connection = peer.connection_snapshot()
    if connection is None or not connection[1] or not peer.connection_is_pinned(connection[0]):
        raise ValueError('owned pinned connection required')
    before = sample_menu(peer)
    def eligible(row):
        return (row['info'][0] == EXPECTED_IDENTITY and row['consistent'] is True
                and row['name'] in PAGES and row['watches'][2] == 0)
    if not eligible(before) or peer.words(ANCHORS) != tuple(ANCHORS.values()):
        raise ValueError('unqualified pre-frame queue observation')
    a = peer.block(BASE, SIZE)
    countdown, = peer.words((0x00350FC8,))
    b = peer.block(BASE, SIZE)
    after = sample_menu(peer)
    if (a != b or not eligible(after) or before != after or
            peer.connection_snapshot() != connection or not peer.connection_is_pinned(connection[0])):
        raise ValueError('queue snapshot changed during sampling')
    channels, free_count = decode_queues(a)
    return ControlQueues(before['name'], channels, free_count, countdown)
