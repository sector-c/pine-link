"""Read-only Sanwa-style serial framing and diagnostic stream parser.

Independently implemented from the publicly documented wire format and
Cobra EX UART captures. This is NOT a complete reader emulator.
"""
from dataclasses import dataclass

STX, ETX, ENQ, ACK, NAK = 0x02, 0x03, 0x05, 0x06, 0x15
_CONTROL = {ENQ: "ENQ", ACK: "ACK", NAK: "NAK"}
_COMMANDS = {
    0x10: "initialize", 0x20: "read-status", 0x33: "read-tracks",
    0x35: "get-data", 0x40: "cancel", 0x53: "write-tracks",
    0x7C: "print-line", 0x80: "eject", 0xB0: "dispense",
    0xF0: "version",
}


class FrameError(ValueError):
    """Malformed serial packet."""


@dataclass(frozen=True)
class Packet:
    command: int
    position: int
    error: int
    state: int
    data: bytes = b""

    @property
    def name(self):
        return _COMMANDS.get(self.command, "unknown")


@dataclass(frozen=True)
class Event:
    kind: str
    packet: Packet | None = None


def _u8(value):
    if type(value) is not int or not 0 <= value <= 255:
        raise FrameError("expected an unsigned 8-bit integer")
    return value


def encode_packet(packet: Packet) -> bytes:
    """Encode a packet for fixture generation; never transmits anything."""
    if not isinstance(packet, Packet) or not isinstance(packet.data, bytes):
        raise FrameError("invalid packet")
    payload = bytes(_u8(n) for n in (
        packet.command, packet.position, packet.error, packet.state
    )) + packet.data
    count = len(payload) + 2  # length includes its own byte and ETX
    if count > 255:
        raise FrameError("packet too long")
    checksum = count ^ ETX
    for byte in payload:
        checksum ^= byte
    return bytes((STX, count)) + payload + bytes((ETX, checksum))


def decode_packet(raw: bytes) -> Packet:
    """Validate length, frame delimiters and XOR BCC before interpretation."""
    if not isinstance(raw, bytes) or len(raw) < 8 or raw[0] != STX:
        raise FrameError("missing start or short packet")
    count = raw[1]
    if count < 6 or len(raw) != count + 2:
        raise FrameError("invalid length")
    if raw[-2] != ETX:
        raise FrameError("missing terminator")
    checksum = count
    for byte in raw[2:-1]:
        checksum ^= byte
    if checksum != raw[-1]:
        raise FrameError("checksum mismatch")
    return Packet(raw[2], raw[3], raw[4], raw[5], raw[6:-2])


class SanwaStream:
    """Incremental, read-only serial capture decoder.

    Unknown bytes and bad candidates are counted. No replies are generated.
    """
    def __init__(self):
        self._pending = bytearray()
        self.rejected = 0
        self.ignored = 0

    def feed(self, chunk: bytes) -> list[Event]:
        if not isinstance(chunk, bytes):
            raise TypeError("chunk must be bytes")
        self._pending.extend(chunk)
        events = []
        while self._pending:
            byte = self._pending[0]
            if byte in _CONTROL:
                events.append(Event(_CONTROL[byte]))
                del self._pending[:1]
                continue
            if byte != STX:
                self.ignored += 1
                del self._pending[:1]
                continue
            if len(self._pending) < 2:
                break
            count = self._pending[1]
            if count < 6:
                self.rejected += 1
                del self._pending[:1]
                continue
            total = count + 2
            if len(self._pending) < total:
                break
            try:
                packet = decode_packet(bytes(self._pending[:total]))
            except FrameError:
                self.rejected += 1
                del self._pending[:1]  # resynchronize after malformed packet
                continue
            events.append(Event("PACKET", packet))
            del self._pending[:total]
        return events

    @property
    def pending(self) -> int:
        return len(self._pending)
