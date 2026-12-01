# SPDX-License-Identifier: GPL-3.0-only
"""Read-only experimental Cobra UART TX history observer via stock PCSX2x6 PINE.

The inferred IOP byte region is *not* an authorized device interface, cannot
supply RX, and may be overwritten after a VM reset or driver reload.
"""
import argparse
from dataclasses import dataclass
import json
import sys
import time
from pathlib import Path

from loco.sanwa import decode_packet, FrameError

IOP_SIZE = 0x200000
IOP_KSEG1 = 0xbc000000
# From genuine unmodified Cobra EX boot UART captures, independently verified.
_INIT = bytes.fromhex('020710000000310325')
_MAX_BYTES = 512


class AmbiguousHistory(RuntimeError):
    pass


@dataclass(frozen=True)
class History:
    offset: int
    frames: tuple[bytes, ...]
    consumed: int

    @property
    def commands(self):
        return tuple(frame[2] for frame in self.frames)


def _walk_frames(blob: bytes, pos: int, limit=_MAX_BYTES) -> History:
    """Accept checksum-valid contiguous Sanwa packets; stop on foreign bytes."""
    frames = []
    at = pos
    end = min(len(blob), pos + limit)
    while at + 8 <= end and blob[at] == 0x02:
        total = blob[at + 1] + 2
        if total < 8 or at + total > end:
            break
        raw = blob[at:at + total]
        try:
            decode_packet(raw)
        except FrameError:
            break
        frames.append(raw)
        at += total
    return History(pos, tuple(frames), at - pos)


def locate_history(iop_snapshot: bytes) -> History | None:
    """Read-only discovery; requires >=2 exact adjacent init frames, unique.

    Repetition is a research fingerprint, not proof of a stable memory queue.
    A sole init frame can also appear in code or unrelated buffers.
    """
    if len(iop_snapshot) != IOP_SIZE:
        raise ValueError('require one complete 2 MiB IOP RAM snapshot')
    signature = _INIT + _INIT
    hits = []
    start = 0
    while (i := iop_snapshot.find(signature, start)) >= 0:
        start = i + 1
        if i >= len(_INIT) and iop_snapshot[i - len(_INIT):i] == _INIT:
            continue  # interior of a longer run, not a separate candidate
        row = _walk_frames(iop_snapshot, i)
        if len(row.frames) >= 2:
            hits.append(row)
    if len(hits) > 1:
        raise AmbiguousHistory(f'{len(hits)} distinct UART-history candidates; refuse to guess')
    return hits[0] if hits else None


class HistoryMonitor:
    """Records append-only, validated frames; refuses resets/reuse as new TX.

    This cannot distinguish the original UART TX source from an exact RAM
    mirror, and must not provide a reader connected/ready signal.
    """
    def __init__(self):
        self._offset = None
        self._original_frames = ()
        self._seen_frames = ()
        self._last_command_count = 0
        self._retired = False

    @property
    def offset(self):
        return self._offset

    def advance(self, snapshot: bytes) -> tuple[bytes, ...]:
        if self._retired:
            raise RuntimeError('history invalidated; reset requires a new monitor')
        if len(snapshot) != IOP_SIZE:
            raise ValueError('IOP snapshot must be exactly 2 MiB')
        if self._offset is None:
            row = locate_history(snapshot)
            if row is None:
                return ()
            self._offset = row.offset
            self._original_frames = row.frames
            self._seen_frames = row.frames
            return row.frames
        row = _walk_frames(snapshot, self._offset)
        if len(row.frames) < len(self._seen_frames) or row.frames[:len(self._seen_frames)] != self._seen_frames:
            self._retired = True
            raise RuntimeError('IOP UART history changed or regressed: fail closed')
        additional = row.frames[len(self._seen_frames):]
        self._seen_frames = row.frames
        return additional


def read_iop(pine):
    """Stock PINE 2 MiB read. Individual calls are bounded to 1024 words."""
    import struct
    output = bytearray()
    for off in range(0, IOP_SIZE, 4096):
        values = pine.words(range(IOP_KSEG1 + off, IOP_KSEG1 + off + 4096, 4))
        if len(values) != 1024:
            raise RuntimeError('short IOP PINE read')
        output.extend(struct.pack('<1024I', *values))
    return bytes(output)


def inspect_snapshots(files):
    monitor = HistoryMonitor()
    result = []
    for f in files:
        data = Path(f).read_bytes()
        additional = monitor.advance(data)
        result.append({'snapshot':str(f), 'offset':monitor.offset,
                       'new_packets': [x.hex() for x in additional],
                       'new_commands': [f'0x{x[2]:02X}' for x in additional],
                       'reader_response_verified': False})
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--snapshot',type=Path,nargs='+', help='private raw IOP snapshots in time order')
    source.add_argument('--pine',help='already running and independently booted PCSX2x6 Unix PINE endpoint')
    parser.add_argument('--seconds',type=float,default=10.0,help='bounded read-only polling, default 10s')
    args=parser.parse_args(argv)
    if args.snapshot:
        try:rows=inspect_snapshots(args.snapshot)
        except (OSError,RuntimeError,ValueError) as exc:
            print(json.dumps({'status':'unqualified','error':str(exc)}));return 2
        print(json.dumps(rows,indent=2));return 0
    if not 0<args.seconds<=120:
        parser.error('seconds must be 0..120')
    from pine_sol import Pine
    from arcade_profiles import identify
    peer=Pine(args.pine)
    try:
        profile=identify(peer)
        if profile.id not in ('cobra.ex','cobra.jp'):
            raise RuntimeError('exact supported Cobra executable required')
        epoch=peer.connection_snapshot()
        if epoch is None:
            raise RuntimeError('peer connection epoch unknown')
        peer.pin_connection(epoch[0])
        monitor=HistoryMonitor()
        end=time.monotonic()+args.seconds
        while time.monotonic()<end:
            if not peer.connection_is_pinned(epoch[0]):
                raise RuntimeError('PINE connection generation changed')
            frame=read_iop(peer)
            if not peer.connection_is_pinned(epoch[0]) or identify(peer).id!=profile.id:
                raise RuntimeError('emulator game or connection changed')
            new=monitor.advance(frame)
            for packet in new:
                print(json.dumps({'state':'read-only-observation',
                                  'iop_offset':monitor.offset,'command':f'0x{packet[2]:02x}',
                                  'packet_hex':packet.hex(), 'reader_response_verified':False}),flush=True)
        return 0
    except (OSError,EOFError,RuntimeError,ValueError) as exc:
        print(json.dumps({'state':'unqualified', 'reason':str(exc),
                          'reader_response_verified':False}),file=sys.stderr)
        return 2
    finally:
        peer.close()


if __name__=='__main__':
    raise SystemExit(main())
