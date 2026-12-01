"""Experimental GT3 pre-boot/late-connect HostFS transport, host half only.

Stock PCSX2 HostFS supplies IOP ioman open/read/write/lseek on host: files.
The *unwritten* PDI1394 replacement must implement the other half. No PINE
writes, executable patches, guest process ownership or automatic gameplay.

One writer per file: guest writes TX, host writes RX. Double-slot stamped
records reject torn and stale data; file CRC detects accidents, not attackers.
A fresh host nonce/echo handshake is mandatory even if a stale READY exists.
"""
from dataclasses import dataclass
from pathlib import Path
import os
import secrets
import struct
import time
import zlib

MAGIC = b'PINEGT3\x01'
VERSION = 1
PAYLOAD_MAX = 1024
HEADER = struct.Struct('<8sBBHQQ16s16sI')
TAIL = struct.Struct('<QI4s')
SLOT_BYTES = HEADER.size + PAYLOAD_MAX + TAIL.size
FILE_BYTES = SLOT_BYTES * 2
ZERO_ID = bytes(16)
K_READY, K_HELLO, K_HELLO_ACK, K_PING, K_PONG, K_DATA, K_CLOSE = range(1, 8)
KINDS = frozenset((K_READY, K_HELLO, K_HELLO_ACK, K_PING, K_PONG, K_DATA, K_CLOSE))
TX_NAME, RX_NAME = 'PINEGT3.TX', 'PINEGT3.RX'


class BridgeRejected(ValueError):
    pass


def _id(value):
    return type(value) is bytes and len(value) == 16


def _valid_u64(n):
    return type(n) is int and 0 <= n <= 0xFFFFFFFFFFFFFFFF


@dataclass(frozen=True)
class Frame:
    kind: int
    seq: int
    ack: int
    guest_id: bytes
    host_id: bytes
    payload: bytes = b''

    def __post_init__(self):
        if (type(self.kind) is not int or self.kind not in KINDS
                or not _valid_u64(self.seq) or self.seq == 0
                or not _valid_u64(self.ack)
                or not _id(self.guest_id) or not _id(self.host_id)
                or type(self.payload) is not bytes or len(self.payload) > PAYLOAD_MAX):
            raise BridgeRejected('invalid GT3 HostFS frame')

    def encode(self):
        pre = HEADER.pack(MAGIC, VERSION, self.kind, len(self.payload),
                          self.seq, self.ack, self.guest_id, self.host_id, 0)
        crc = zlib.crc32(pre[:-4] + self.payload) & 0xffffffff
        return (pre[:-4] + struct.pack('<I', crc) +
                self.payload.ljust(PAYLOAD_MAX, b'\0') +
                TAIL.pack(self.seq, crc, b'GT3!'))

    @staticmethod
    def decode(data):
        if len(data) != SLOT_BYTES:
            return None
        try:
            magic, version, kind, length, seq, ack, guest, host, crc = HEADER.unpack_from(data)
            tail_seq, tail_crc, tail_magic = TAIL.unpack_from(data, SLOT_BYTES - TAIL.size)
            if (magic != MAGIC or version != VERSION or kind not in KINDS
                    or not 0 < seq <= 0xffffffffffffffff or length > PAYLOAD_MAX
                    or tail_seq != seq or tail_crc != crc or tail_magic != b'GT3!'):
                return None
            payload = data[HEADER.size:HEADER.size + length]
            if zlib.crc32(data[:HEADER.size - 4] + payload) & 0xffffffff != crc:
                return None
            return Frame(kind, seq, ack, guest, host, payload)
        except (ValueError, struct.error):
            return None


def _fd(path, flags):
    # Refuse symlinks on platforms that support O_NOFOLLOW. No arbitrary path
    # traversal: callers supply only the fixed file names under their media dir.
    return os.open(path, flags | getattr(os, 'O_NOFOLLOW', 0))


def ensure_mailboxes(media):
    """Create only fixed-size, private regular files, never overwrite old data.

    Files are precreated at game-setup time; a guest can then boot and write
    READY before PiNE.LINK starts. Reopening does not truncate stale records.
    """
    media = Path(media).resolve(strict=True)
    if not media.is_dir():
        raise BridgeRejected('private media directory required')
    for name in (TX_NAME, RX_NAME):
        path = media / name
        try:
            fd = _fd(path, os.O_CREAT | os.O_EXCL | os.O_RDWR)
        except FileExistsError:
            fd = _fd(path, os.O_RDWR)
            try:
                if os.fstat(fd).st_size != FILE_BYTES:
                    raise BridgeRejected('unexpected mailbox size; refuse to overwrite')
            finally:
                os.close(fd)
            continue
        try:
            os.fchmod(fd, 0o600) if hasattr(os, 'fchmod') else None
            os.ftruncate(fd, FILE_BYTES)
        finally:
            os.close(fd)
    return media


class Mailbox:
    """Fixed offsets so an IOP IRX can keep its ioman file handles open."""

    def __init__(self, media):
        self.media = ensure_mailboxes(media)

    def read(self, name):
        if name not in (TX_NAME, RX_NAME):
            raise BridgeRejected('unrecognized mailbox')
        fd = _fd(self.media / name, os.O_RDONLY)
        try:
            if os.fstat(fd).st_size != FILE_BYTES:
                raise BridgeRejected('mailbox layout changed')
            data = os.read(fd, FILE_BYTES)
        finally:
            os.close(fd)
        if len(data) != FILE_BYTES:
            raise BridgeRejected('short mailbox read')
        return max(self.read_all_from_bytes(data), key=lambda v: v.seq, default=None)

    @staticmethod
    def read_all_from_bytes(data):
        records = (Frame.decode(data[:SLOT_BYTES]), Frame.decode(data[SLOT_BYTES:]))
        return tuple(sorted((v for v in records if v is not None), key=lambda v: v.seq))

    def read_all(self, name):
        if name not in (TX_NAME, RX_NAME):
            raise BridgeRejected('unrecognized mailbox')
        fd = _fd(self.media / name, os.O_RDONLY)
        try:
            if os.fstat(fd).st_size != FILE_BYTES:
                raise BridgeRejected('mailbox layout changed')
            data = os.read(fd, FILE_BYTES)
        finally:
            os.close(fd)
        if len(data) != FILE_BYTES:
            raise BridgeRejected('short mailbox read')
        return self.read_all_from_bytes(data)

    def write(self, name, frame):
        if name not in (TX_NAME, RX_NAME) or type(frame) is not Frame:
            raise BridgeRejected('exact frame and mailbox required')
        fd = _fd(self.media / name, os.O_WRONLY)
        try:
            if os.fstat(fd).st_size != FILE_BYTES:
                raise BridgeRejected('mailbox layout changed')
            offset = (frame.seq & 1) * SLOT_BYTES
            # A reader sees either a CRC-verified whole record or a rejection.
            # Reused slots never have the same seq in a live generation.
            encoded = frame.encode()
            while encoded:
                written = os.pwrite(fd, encoded, offset) if hasattr(os, 'pwrite') else self._seekwrite(fd, encoded, offset)
                if written <= 0:
                    raise OSError('incomplete HostFS spool write')
                encoded = encoded[written:]
                offset += written
        finally:
            os.close(fd)

    @staticmethod
    def _seekwrite(fd, data, offset):
        os.lseek(fd, offset, os.SEEK_SET)
        return os.write(fd, data)


class HostBridge:
    """One IOP guest instance. Restarting this host creates a new host_id.

    Only the future guest IRX may write READY / HELLO_ACK to TX. A preexisting
    READY is never trusted as a current connection: it must echo a challenge.
    """
    def __init__(self, media, *, clock=time.monotonic, timeout=3.0, rng=secrets.token_bytes):
        if not callable(clock) or not callable(rng) or type(timeout) not in (int, float) or not 0 < timeout <= 60:
            raise BridgeRejected('invalid clock or timeout')
        self.mailbox = Mailbox(media)
        self.clock, self.timeout, self._rng = clock, timeout, rng
        self.host_id = rng(16)
        if not _id(self.host_id) or self.host_id == ZERO_ID:
            raise BridgeRejected('fresh host generation required')
        last = self.mailbox.read(RX_NAME)
        self._seq = last.seq if last is not None else 0
        self._guest_seq = 0
        self._guest_id = ZERO_ID
        self._challenge = b''
        self._hello_seq = 0
        self._hello_started = None
        self._last_liveness = None
        self.state = 'awaiting-adapter'
        self._received = []

    def _send(self, kind, payload=b'', ack=None):
        self._seq += 1
        if self._seq >= 0xffffffffffffffff:
            raise BridgeRejected('host sequence exhausted')
        frame = Frame(kind, self._seq, self._guest_seq if ack is None else ack,
                      self._guest_id, self.host_id, payload)
        self.mailbox.write(RX_NAME, frame)
        return frame

    @property
    def guest_id(self):
        return self._guest_id

    def poll(self):
        now = self.clock()
        if (self._hello_started is not None and self.state == 'awaiting-ack'
                and now - self._hello_started > self.timeout):
            self.state = 'stale-reconnect-required'
            self._hello_started = None
            self._challenge = b''
        if self._last_liveness is not None and now - self._last_liveness > self.timeout:
            self.state = 'stale-reconnect-required'
            self._last_liveness = None
            self._hello_seq = 0
            self._challenge = b''
        # Consume BOTH validated TX slots in sequence, not only newest.
        # Original IOP DATA immediately followed by a PONG can occupy both
        # slots before our next poll. Newest-only reading silently dropped
        # original EE PFIM requests and later poisoned the 7s SIF wait.
        for frame in self.mailbox.read_all(TX_NAME):
            if frame.seq <= self._guest_seq:
                continue
            self._guest_seq = frame.seq
            if frame.guest_id == ZERO_ID:
                continue
            if frame.guest_id != self._guest_id:
                self._guest_id = frame.guest_id
                self.state = 'awaiting-ack'
                self._challenge = self._rng(16)
                self._hello_seq = self._send(K_HELLO, self._challenge).seq
                self._hello_started = now
                continue
            if self.state == 'awaiting-ack':
                if (frame.kind == K_HELLO_ACK and frame.host_id == self.host_id
                        and frame.ack == self._hello_seq
                        and frame.payload == self._challenge):
                    self.state = 'connected'
                    self._last_liveness = now
                    self._hello_started = None
                    self._send(K_PING)
                continue
            if self.state == 'connected':
                if frame.host_id != self.host_id:
                    self.state = 'stale-reconnect-required'
                    self._last_liveness = None
                    continue
                if frame.kind == K_CLOSE:
                    self.state = 'awaiting-adapter'
                    self._last_liveness = None
                elif frame.kind in (K_PONG, K_DATA):
                    self._last_liveness = now
                    if frame.kind == K_DATA:
                        self._received.append(frame.payload)
                continue
            if frame.kind == K_READY:
                self.state = 'awaiting-ack'
                self._challenge = self._rng(16)
                self._hello_seq = self._send(K_HELLO, self._challenge).seq
                self._hello_started = now
        return self.state

    def send(self, payload):
        if self.state != 'connected' or type(payload) is not bytes or len(payload) > PAYLOAD_MAX:
            raise BridgeRejected('active synchronized guest and bounded bytes required')
        return self._send(K_DATA, payload)

    def ping(self):
        """Maintain a connected idle original GT3 IOP peer.

        Do not overwrite an outstanding DATA delivery: callers serialize
        heartbeat with their sequence-bound response acknowledgement.
        """
        if self.state != 'connected':
            raise BridgeRejected('GT3 heartbeat requires connected peer')
        return self._send(K_PING)

    def receive(self):
        values = tuple(self._received)
        self._received.clear()
        return values

    def close(self):
        if self.state == 'connected':
            self._send(K_CLOSE)
        self.state = 'closed'
        self._last_liveness = None
        self._received.clear()


class SimulatedIop:
    """Deterministic test peer, not real GT3 or proof an IRX exists."""
    def __init__(self, media, *, boot_id=None):
        self.mailbox = Mailbox(media)
        self.guest_id = secrets.token_bytes(16) if boot_id is None else boot_id
        if not _id(self.guest_id) or self.guest_id == ZERO_ID:
            raise BridgeRejected('valid guest boot nonce required')
        old = self.mailbox.read(TX_NAME)
        self._seq = 0 if old is None else old.seq
        self._host_seq = 0
        self.host_id = ZERO_ID

    def _send(self, kind, payload=b'', ack=None):
        self._seq += 1
        f = Frame(kind, self._seq, self._host_seq if ack is None else ack,
                  self.guest_id, self.host_id, payload)
        self.mailbox.write(TX_NAME, f)
        return f

    def boot(self):
        return self._send(K_READY)

    def poll(self):
        frame = self.mailbox.read(RX_NAME)
        if frame is None or frame.seq <= self._host_seq:
            return False
        self._host_seq = frame.seq
        if frame.kind == K_HELLO and frame.guest_id == self.guest_id:
            self.host_id = frame.host_id
            self._send(K_HELLO_ACK, frame.payload)
        elif frame.host_id == self.host_id and frame.kind == K_PING:
            self._send(K_PONG)
        elif frame.host_id == self.host_id and frame.kind == K_DATA:
            self._send(K_PONG)
        elif frame.host_id == self.host_id and frame.kind == K_CLOSE:
            self.host_id = ZERO_ID
        return True

    def data(self, payload):
        if self.host_id == ZERO_ID:
            raise BridgeRejected('no host handshake')
        return self._send(K_DATA, payload)
