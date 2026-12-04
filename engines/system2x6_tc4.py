"""Offline TC4 data datagram codec (static model, not a guest-memory writer).

No socket emulation, list ownership, ping handling or boot bypass is provided.
Little-endian header words are an assumption from the EE native structure;
confirm with a native capture before qualifying a writable engine.
"""
import hashlib
import struct
from dataclasses import dataclass

DATAGRAM_BYTES = 0x440
HEADER_BYTES = 0x40
CHUNK_BYTES = 0x3f0
STREAM_CAPACITY = 0x2800
FIRST, LAST = 1, 2
TYPE_MASK = 0xfff
HEADER = struct.Struct('<7I')


@dataclass(frozen=True)
class DataBlock:
    frame: int
    index: int
    first: bool
    last: bool
    sequence: int
    payload: bytes


def decode_data(raw):
    """Validate one native-sized data datagram; never dispatch game records."""
    if len(raw) != DATAGRAM_BYTES:
        raise ValueError('TC4 datagram length')
    used, kind, frame, flags, offset, length, sequence = HEADER.unpack_from(raw)
    if kind & TYPE_MASK:
        raise ValueError('TC4 non-data datagram')
    if offset != HEADER_BYTES or not 16 < length <= CHUNK_BYTES + 16:
        raise ValueError('TC4 payload bounds')
    if used != offset + length or used > len(raw):
        raise ValueError('TC4 used length')
    payload = bytes(raw[offset:used - 16])
    if hashlib.md5(payload).digest() != raw[used - 16:used]:
        raise ValueError('TC4 chunk MD5 mismatch')
    index = flags >> 16
    first, last = bool(flags & FIRST), bool(flags & LAST)
    if first != (index == 0) or index >= (STREAM_CAPACITY + CHUNK_BYTES - 1) // CHUNK_BYTES:
        raise ValueError('TC4 block index/first mismatch')
    return DataBlock(frame, index, first, last, sequence, payload)


class FrameAssembler:
    """Reassemble opaque data blocks, discarding a partial frame on any error."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.frame = None
        self.next_index = 0
        self.buffer = bytearray()

    def push(self, raw):
        try:
            block = decode_data(raw)
            if block.first:
                if self.frame is not None:
                    raise ValueError('TC4 unfinished peer frame')
                self.frame = block.frame
            if self.frame != block.frame or self.next_index != block.index:
                raise ValueError('TC4 frame or block discontinuity')
            if len(self.buffer) + len(block.payload) > STREAM_CAPACITY:
                raise ValueError('TC4 frame exceeds stream capacity')
            self.buffer.extend(block.payload)
            self.next_index += 1
            if not block.last:
                return None
            result = (self.frame, bytes(self.buffer))
            self.reset()
            return result
        except ValueError:
            self.reset()
            raise
