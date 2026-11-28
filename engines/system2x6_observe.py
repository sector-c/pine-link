"""Explicit, read-only System 2x6 research engine. Not a multiplayer relay."""
from dataclasses import dataclass
import argparse
import hashlib
import json
import math
import struct
import time

ENGINE = 'system2x6-observe-v1'
EE_SIZE = 0x08000000
KSEG0 = 0x80000000
# EX CBRLOAD SHA256 61876aaebfd02ad8793ac9b887ee01432d91e8f47c896d5e50e8678fa8f34e89.
# Original instruction anchors; not a full executable hash or live qualification.
SIGNATURES = ((0x1004dc, 0x0c0974c4), (0x100588, 0x0c09761c),
              (0x25d310, 0x3c0100c7), (0x25d490, 0x27bdffb0),
              (0x25d5d4, 0x0c096960), (0x25dc0c, 0x0c0968f0),
              (0x25df60, 0x27bde940), (0x25e2f4, 0xa42241a4),
              (0x551570, 0x00003155), (0x1d1e80, 0x92020005),
              (0x1d1e84, 0xa222004e), (0x1d1e90, 0x14620007))

# Independently read from the archived CBR1 EE slot-3 image.
JP_SIGNATURES = ((0x1004dc, 0x0c097524), (0x100588, 0x0c09767c),
                 (0x25d490, 0x3c0100c7), (0x25d610, 0x27bdffb0),
                 (0x25d754, 0x0c0969c0), (0x25dd8c, 0x0c096950),
                 (0x25e0e0, 0x27bde940), (0x25e474, 0xa42243a4),
                 (0x551770, 0x0000314a), (0x1d1fc0, 0x92020005),
                 (0x1d1fc4, 0xa222004e), (0x1d1fd0, 0x14620007))


@dataclass(frozen=True)
class CobraProfile:
    revision: str
    header: bytes
    data_delta: int
    signatures: tuple

    def offset(self, ex_offset):
        # Only use with the individually compared transport/data fields below
        # and in the experimental frame relay. Not a general code relocation.
        return ex_offset + self.data_delta


PROFILES = {
    'CBR2': CobraProfile('CBR2', b'U1', 0, SIGNATURES),
    'CBR1': CobraProfile('CBR1', b'J1', 0x200, JP_SIGNATURES),
}


def ee_address(offset, size=4):
    if (type(offset) is not int or type(size) is not int or offset < 0 or
            size <= 0 or offset % 4 or size % 4 or offset + size > EE_SIZE):
        raise ValueError('aligned physical System 2x6 EE range required')
    return KSEG0 + offset


class ArcadeObserver:
    def detect(self, p):
        identity, status = p.info()
        if len(identity) != 3 or identity[0].lower() != 'nm00021' or status not in (0, 1):
            raise RuntimeError('not a recognized running/paused Cobra endpoint')
        matches = [profile for profile in PROFILES.values()
                   if all(p.read(ee_address(a)) == w for a, w in profile.signatures[:2])]
        if len(matches) != 1:
            raise RuntimeError('unknown or ambiguous Cobra executable revision')
        profile = matches[0]
        if any(p.read(ee_address(a)) != w for a, w in profile.signatures):
            raise RuntimeError('Cobra loaded-code signature mismatch')
        return profile, identity, status

    def check(self, p):
        _, identity, status = self.detect(p)
        return identity, status

    def sample(self, p):
        before = self.detect(p)
        profile, identity, status = before
        # Physical offsets are selected by loaded code, never language.
        def block(offset, size):
            result = p.block(ee_address(profile.offset(offset), size), size)
            if len(result) != size:
                raise RuntimeError('short EE read')
            return result
        def words(offset, count):
            return struct.unpack('<' + 'I' * count, block(offset, count * 4))
        flags = words(0xc741a8, 6)
        source, dest, tx_len, rx_len = words(0xc751c0, 4)
        rx_alt_len = words(0xc75a00, 1)[0]
        selector = words(0xcf4e1c, 1)[0]
        local_port = words(0xc74190, 1)[0] & 0xffff
        peer_port = words(0xc741a4, 1)[0] & 0xffff
        buffers = {name: hashlib.sha256(block(offset, 0x800)).hexdigest()
                   for name, offset in (('tx', 0xc741c0), ('rx', 0xc749c0), ('rx_alt', 0xc75200))}
        if self.detect(p) != before:
            raise RuntimeError('endpoint identity or VM status changed during sample')
        return dict(identity=identity, status=status, revision=profile.revision, selector=selector,
                    local_port=local_port, peer_port=peer_port, flags=flags[-1],
                    transport_words=list(flags[:-1]), tx_source=source, rx_destination=dest,
                    tx_length_field=tx_len, rx_length_field=rx_len,
                    alternate_rx_length_field=rx_alt_len, buffer_sha256=buffers,
                    coherent_snapshot=False)

    def run(self, clients, seconds, interval, emit=print):
        if not 1 <= len(clients) <= 2 or len({p.endpoint for p in clients}) != len(clients):
            raise ValueError('one or two distinct endpoints required')
        if not math.isfinite(seconds) or not 0 < seconds <= 60 or not math.isfinite(interval) or not .05 <= interval <= 5:
            raise ValueError('invalid observation timing')
        initial = [(profile.revision, identity) for profile, identity, _ in
                   (self.detect(p) for p in clients)]
        if any(i != initial[0] for i in initial):
            raise RuntimeError('endpoint revision or metadata mismatch')
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            rows = [self.sample(p) for p in clients]
            if any((r['revision'], r['identity']) != i for r, i in zip(rows, initial)):
                raise RuntimeError('endpoint metadata changed')
            emit(json.dumps(dict(engine=ENGINE, samples=rows)))
            time.sleep(min(interval, max(0, deadline-time.monotonic())))


def cli(argv, client_factory, engine_factory=ArcadeObserver):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('endpoints', nargs='+')
    parser.add_argument('--seconds', type=float, default=5)
    parser.add_argument('--interval', type=float, default=.25)
    args = parser.parse_args(argv)
    clients = [client_factory(e) for e in args.endpoints]
    try:
        engine_factory().run(clients, args.seconds, args.interval)
    except (OSError, EOFError, RuntimeError, ValueError, KeyboardInterrupt) as exc:
        print('ARCADE OBSERVATION STOPPED:', exc)
        return 1
    finally:
        for client in clients:
            client.close()
    return 0
