"""Explicit, read-only System 2x6 research engine. Not a multiplayer relay."""
import argparse
import hashlib
import json
import math
import struct
import time

from arcade_profiles import EX, PROFILES, EE_SIZE, KSEG0, ee_address, identify

ENGINE = 'system2x6-observe-v1'

# Keep legacy imports and the default EX observer compatible with FrameRelay.
SIGNATURES = EX.signatures


class ArcadeObserver:
    def __init__(self, profile=EX):
        if profile not in PROFILES:
            raise ValueError('unsupported built-in arcade profile')
        self.profile = profile

    def check(self, p):
        identity, status = p.info()
        if len(identity) != 3 or identity[0].lower() != self.profile.serial or status not in (0, 1):
            raise RuntimeError('not a recognized running/paused Cobra endpoint')
        for offset, word in self.profile.signatures:
            if p.read(ee_address(offset)) != word:
                raise RuntimeError(self.profile.id + ' loaded-code signature mismatch')
        return identity, status

    def sample(self, p):
        before = self.check(p)
        def block(offset, size):
            result = p.block(ee_address(offset + self.profile.data_delta, size), size)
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
        if self.check(p) != before:
            raise RuntimeError('endpoint identity or VM status changed during sample')
        return dict(identity=before[0], status=before[1], revision=self.profile.id, selector=selector,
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
        initial = [self.check(p)[0] for p in clients]
        if any(i != initial[0] for i in initial):
            raise RuntimeError('endpoint metadata mismatch')
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            rows = [self.sample(p) for p in clients]
            if any(r['identity'] != i for r, i in zip(rows, initial)):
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
        if not 1 <= len(clients) <= 2:
            raise ValueError('one or two distinct endpoints required')
        profiles = [identify(p) for p in clients]
        if any(profile != profiles[0] for profile in profiles):
            raise RuntimeError('arcade executable revision mismatch')
        engine_factory(profiles[0]).run(clients, args.seconds, args.interval)
    except (OSError, EOFError, RuntimeError, ValueError, struct.error, KeyboardInterrupt) as exc:
        print('ARCADE OBSERVATION STOPPED:', exc)
        return 1
    finally:
        for client in clients:
            client.close()
    return 0
