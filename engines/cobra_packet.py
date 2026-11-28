"""Pure Cobra game-layer framing; no guest reads or writes.

EX framing has paused-relay evidence. JP framing is statically matched,
not yet qualified by cooperative traffic. Never infer a revision from a packet.
"""


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def encode(payload, header=b'U1'):
    require(header in (b'U1', b'J1'), 'unsupported revision header')
    require(isinstance(payload, bytes) and 7 <= len(payload) <= 2045, 'source length')
    require(payload[:2] == header, 'source header')
    return b'\0' + payload + bytes([(1 + sum(payload)) & 255])


def decode(wire, header=b'U1'):
    require(header in (b'U1', b'J1'), 'unsupported revision header')
    require(isinstance(wire, bytes) and 9 <= len(wire) <= 2047, 'wire length')
    require(wire[0] == 0 and wire[1:3] == header, 'wire header')
    require(wire[-1] == (1 + sum(wire[1:-1])) & 255, 'wire checksum')
    return wire[1:]


def check_receipt(before, after, source, header=b'U1'):
    require(header in (b'U1', b'J1'), 'unsupported revision header')
    require(isinstance(source, bytes) and 7 <= len(source) <= 2045 and source[:2] == header,
            'peer source header')
    require(after['ack'] == source[5], 'peer acknowledgement not consumed')
    expected = (before['expected'] + int(source[6] == before['expected'])) & 255
    require(after['expected'] == expected, 'peer sequence not consumed')
