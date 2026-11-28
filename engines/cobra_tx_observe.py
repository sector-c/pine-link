"""Best-effort read-only Cobra TX consistency probe. Not a relay ownership lock."""
from dataclasses import dataclass
from hashlib import sha256
from arcade_profiles import PROFILES, ee_address, identify


@dataclass(frozen=True)
class TxObservation:
    counter: int
    mode: int
    size: int
    digest: str


def sample_tx(client, profile):
    """Return a repeated, counter-consistent TX observation or None on drift.

    A match cannot rule out ABA or guest mutation between individual reads.
    The game header's big-endian counter is the context counter plus one.
    Never use this as proof of an atomic snapshot or permission to write RX.
    """
    if profile not in PROFILES or identify(client) != profile:
        raise RuntimeError('Cobra revision mismatch')
    identity = client.info()
    if identity[1] != 0:
        raise RuntimeError('TX observation requires running VM')
    d = profile.data_delta
    def word(offset):
        return client.read(ee_address(offset + d))
    def state():
        return (word(0x75b980) & 0xffff, word(0x75b970),
                word(0xc751c0), word(0xc751c8))
    first = state()
    counter, mode, pointer, length = first
    if mode not in (2, 3) or pointer != 0x75b170 + d or not 8 <= length <= 2046:
        return None
    n = (length + 2) & ~3
    def payload():
        raw = client.block(ee_address(pointer, n), n)
        if len(raw) != n:
            raise RuntimeError('short TX read')
        return raw[:length - 1]
    one = payload()
    middle = state()
    two = payload()
    last = state()
    if identify(client, identity) != profile:
        raise RuntimeError('Cobra revision changed')
    if first != middle or first != last or one != two:
        return None
    if (one[:2] != profile.packet_header or one[4] != mode or
            int.from_bytes(one[2:4], 'big') != ((counter + 1) & 0xffff)):
        return None
    return TxObservation(counter, mode, len(one), sha256(one).hexdigest())
