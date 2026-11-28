"""Built-in read-only System 2x6 identity profiles; not writable .protocol files."""
import re
from dataclasses import dataclass

EE_SIZE = 0x08000000
KSEG0 = 0x80000000


def ee_address(offset, size=4):
    if (type(offset) is not int or type(size) is not int or offset < 0 or
            size <= 0 or offset % 4 or size % 4 or offset + size > EE_SIZE):
        raise ValueError('aligned physical System 2x6 EE range required')
    return KSEG0 + offset


@dataclass(frozen=True)
class ArcadeProfile:
    id: str
    title: str
    serial: str
    elf_sha256: str
    signatures: tuple
    data_delta: int
    relay_engine: str | None = None
    observer_engine: str = 'system2x6-observe-v1'
    packet_header: bytes = b'U1'

    @property
    def selector(self):
        return 0xcf4e1c + self.data_delta


# Exact original code words, not a uniform code relocation. Data deltas apply
# ONLY to the independently traced networking map, not arbitrary game memory.
EX = ArcadeProfile('cobra.ex', 'Cobra the Arcade (CBR2 EX)', 'nm00021',
                   '61876aaebfd02ad8793ac9b887ee01432d91e8f47c896d5e50e8678fa8f34e89',
                   ((0x1004dc, 0x0c0974c4), (0x100588, 0x0c09761c),
                    (0x25d310, 0x3c0100c7), (0x25d490, 0x27bdffb0),
                    (0x25d5d4, 0x0c096960), (0x25dc0c, 0x0c0968f0),
                    (0x25df60, 0x27bde940), (0x25e2f4, 0xa42241a4)),
                   0, 'system2x6-frame-relay-experimental-v1')
JP = ArcadeProfile('cobra.jp', 'Cobra the Arcade (CBR1 JP)', 'nm00021',
                   '1ff83980f604e51e3ededc036f7006bc17c60a3a6c2da18b5cc438e75af04e39',
                   ((0x1004dc, 0x0c097524), (0x100588, 0x0c09767c),
                    (0x25d490, 0x3c0100c7), (0x25d610, 0x27bdffb0),
                    (0x25d754, 0x0c0969c0), (0x25dd8c, 0x0c096950),
                    (0x25e0e0, 0x27bde940), (0x25e474, 0xa42243a4)),
                   0x200, packet_header=b'J1')
PROFILES = (EX, JP)


def is_arcade(info):
    """Reserve the Namco arcade serial namespace, including unknown titles."""
    return bool(info and info[0] and re.fullmatch(r'nm[0-9]{5}[a-z]?', info[0][0], re.I))


def identify(client, info=None):
    """Return exactly one built-in fingerprint match or fail closed, read-only."""
    before = client.info()
    if info is not None and before != info:
        raise RuntimeError('endpoint metadata changed during discovery')
    identity, status = before
    if len(identity) != 3 or status not in (0, 1):
        raise RuntimeError('arcade VM not running or paused')
    candidates = [profile for profile in PROFILES if profile.serial == identity[0].lower()]
    if not candidates:
        raise RuntimeError('unsupported arcade game ID')
    matches = [profile for profile in candidates
               if all(client.read(ee_address(offset)) == word
                      for offset, word in profile.signatures)]
    if client.info() != before:
        raise RuntimeError('endpoint metadata changed during fingerprinting')
    if len(matches) != 1:
        raise RuntimeError('unknown or ambiguous arcade executable; wait for supported loaded code')
    return matches[0]
