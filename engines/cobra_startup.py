"""Read-only Cobra native startup readiness, independent of TC2/TC3/GT3.

This is deliberately NOT a packet relay or a cabinet-setting patch. Stock
PCSX2X6 PINE has no VM pause/frame-step command and live writes are not yet
qualified. Every probe requires the existing immutable EX/JP fingerprint.
"""
from dataclasses import dataclass

from arcade_profiles import PROFILES, ee_address
from engines.system2x6_observe import ArcadeObserver
from virtual_nodes import endpoint_key

TX = 0x75b170
RX = 0x75a970
CTX = 0x75b970
FLAGS = 0xc741bc


@dataclass(frozen=True)
class StartupReadiness:
    revision: str
    state: str
    detail: str
    counters: tuple[int, int] | None = None

    @property
    def native_source_active(self):
        return self.state == 'native-source-active'


def probe_native_pair(clients, profile):
    """Inspect a fingerprinted PCB1/PCB2 pair without modifying either VM.

    Clients must already have passed select_arcade_pair and be ordered
    in the native PCB1, PCB2 order. No snapshot is coherent while the VM runs;
    this is a readiness indicator, not authorization to inject packets.
    """
    if profile not in PROFILES or len(clients) != 2 or endpoint_key(clients[0].endpoint) == endpoint_key(clients[1].endpoint):
        raise ValueError('exactly two distinct, built-in Cobra endpoints required')
    inspector = ArcadeObserver(profile)
    delta = profile.data_delta
    counters = []
    baseline_identity = None
    for role, p in enumerate(clients):
        identity, status = inspector.check(p)
        if baseline_identity is not None and identity != baseline_identity:
            raise RuntimeError('Cobra endpoint metadata mismatch')
        baseline_identity = identity
        if status != 0:
            return StartupReadiness(profile.id, 'waiting-running', f'PCB{role+1}: VM is not running')
        def word(offset):
            return p.read(ee_address(offset + delta))
        if word(profile.selector - delta) != role:
            return StartupReadiness(profile.id, 'waiting-cabinets', f'PCB{role+1}: native cabinet ID changed')
        flags = word(FLAGS)
        if flags & ~0x60 != (1 if role == 0 else 9):
            return StartupReadiness(profile.id, 'waiting-native-initialization',
                                    f'PCB{role+1}: native role/transport flags {flags:#x}')
        # These are the original inactive AN986/network-worker state. Nonzero
        # ports or live socket handles are a different mode; do not take over.
        if (word(0xc74190) & 0xffff or word(0xc741a4) & 0xffff or
                tuple(word(n) for n in (0xc741b0, 0xc741b4, 0xc741b8)) != (0xffffffff,)*3):
            return StartupReadiness(profile.id, 'native-network-active',
                                    f'PCB{role+1}: original transport is not inactive')
        if word(0xc751c0) != TX + delta or word(0xc751c4) != RX + delta:
            return StartupReadiness(profile.id, 'waiting-native-initialization',
                                    f'PCB{role+1}: game-layer buffers not initialized')
        if word(0xc751cc) or word(0xc75a00):
            return StartupReadiness(profile.id, 'waiting-receive',
                                    f'PCB{role+1}: original RX queue not empty')
        n = word(0xc751c8)
        mode = word(CTX)
        if mode not in (2, 3) or not 8 <= n <= 2046:
            return StartupReadiness(profile.id, 'waiting-native-source',
                                    f'PCB{role+1}: game-layer packet source not ready')
        header = p.block(ee_address(TX + delta), 8)
        if len(header) != 8 or header[:2] != profile.packet_header or header[4] != mode:
            return StartupReadiness(profile.id, 'waiting-native-source',
                                    f'PCB{role+1}: native revision-specific header not ready')
        if p.block(ee_address(RX + delta), 4) != b'\x00'*4:
            return StartupReadiness(profile.id, 'waiting-receive',
                                    f'PCB{role+1}: unconsumed game-layer RX')
        counters.append(word(CTX + 16) & 0xffff)
        if inspector.check(p) != (identity, status):
            raise RuntimeError('Cobra metadata/status changed during readiness probe')
    return StartupReadiness(profile.id, 'native-source-observed',
                            'Both native revision-specific packet producers found; no link enabled', tuple(counters))


class CobraStartupMonitor:
    """Require consecutive observed producer progress before reporting readiness.

    A progressing counter does not prove packet deliverability, safety of
    running-memory writes, a real native handshake or cooperative gameplay.
    """
    def __init__(self, profile):
        if profile not in PROFILES:
            raise ValueError('unknown Cobra profile')
        self.profile = profile
        self.previous = None

    def poll(self, clients):
        result = probe_native_pair(clients, self.profile)
        if result.counters is None:
            self.previous = None
            return result
        old = self.previous
        self.previous = result.counters
        if old is None:
            return result
        deltas = tuple((now - was) & 0xffff for was, now in zip(old, result.counters))
        if all(0 < d < 2048 for d in deltas):
            return StartupReadiness(self.profile.id, 'native-source-active',
                                    'Both original revision-specific producers progressing; relay not qualified', result.counters)
        return StartupReadiness(self.profile.id, 'waiting-native-progress',
                                f'Original native counters not both progressing: {deltas}', result.counters)
