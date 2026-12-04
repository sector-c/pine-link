"""Experimental Time Crisis 3 arcade (NM00012, System 246) i.LINK ring relay.

Game-layer EE memory relay between two local PCSX2x6 VMs. Not IEEE 1394
emulation. Same record-ring design as retail TC3 (ee-ring-relay-v1): the game
stages one 3 x 492-byte group per frame at the TX buffer; the native i.LINK
receive thread (never completes under PCSX2x6) would put the peer's group into
a 64-entry ring. This engine does that.

Identification: every NM00012 build reports the PINE identity
('nm00012', '00000000', '') whatever elf= is used, so JP / EX / US are told
apart by instruction fingerprints read from the loaded TC3LOAD, not by CRC.

Roles: LINK AS is a live I/O input bit (0x80 on I/O type 2/3, 0x40 on type 1
at *(io_pointer)+0x12). PCSX2x6's JVS "Link as 2P (right side)" option sets it
(verified live, v0.2.22). The LINK AS 2 (RIGHT) cabinet becomes i.LINK node 1
through the same temporary node-getter patch retail TC3 uses
(andi v0,v0,0x3f -> li v0,1), restored on exit.
"""
import hashlib
import struct
import time
from types import MappingProxyType
from pine_sol import W
from virtual_nodes import endpoint_key

ENGINE = 'system246-tc3-ring-relay-v1'
PROFILE_ID = 'namco.tc3.nm00012'
SERIAL = 'nm00012'
NODE_ORIGINAL, NODE_ONE = 0x3042003F, 0x24020001
RECORD, GROUP, RING = 492, 3, 64

# Per build: TC3LOAD sha256, stream letters, memory map, fingerprint words.
# Fingerprint = node getter, the two main-loop jals (link service, global
# state), the validator's header load, the service's jal to the node getter.
VARIANTS = MappingProxyType({
    'jp': MappingProxyType(dict(
        dongle='NM00012', letters='J0',
        elf_sha256='738827047343a17ff63e977310afd832af77b24a7aacd98e9f95c33d44bc6272',
        memory=MappingProxyType(dict(
            transmit_buffer=0x01DF1DC0, receive_ring=0x01DE9540, producer_index=0x00377F48,
            consumer_index=0x00377F4C, queued_count=0x00377F50, readiness_state=0x00377F40,
            published_node=0x00377FAC, link_object=0x01DE6700, io_pointer=0x01923BA8,
            io_type=0x01923BAC, cabinet=0x01923A34, node_patch=0x0020807C)),
        signatures=((0x0020807C, 0x3042003F), (0x00100300, 0x0C09444C), (0x00100308, 0x0C09324C),
                    (0x0024CAA8, 0x90256C38), (0x00251178, 0x0C08201C)))),
    'ex': MappingProxyType(dict(
        dongle='NM00012E', letters='E0',
        elf_sha256='b025691a8bd275553a4a834daba5fa2af22dd37fddc64bb684f31f963f2dc7c7',
        memory=MappingProxyType(dict(
            transmit_buffer=0x01DF48C0, receive_ring=0x01DEC040, producer_index=0x0037A9CC,
            consumer_index=0x0037A9D0, queued_count=0x0037A9D4, readiness_state=0x0037A9C4,
            published_node=0x0037AA2C, link_object=0x01DE9200, io_pointer=0x019266A8,
            io_type=0x019266AC, cabinet=0x01926534, node_patch=0x0020833C)),
        signatures=((0x0020833C, 0x3042003F), (0x00100300, 0x0C094DE0), (0x00100308, 0x0C093BE0),
                    (0x0024F0F8, 0x902596D8), (0x002537C8, 0x0C0820CC)))),
    'us': MappingProxyType(dict(
        dongle='NM00012U', letters='U0',
        elf_sha256='35c08b7a7a18b52963072d8bdbf00d5252ce5d80f817a8ca668872ba7e95986d',
        memory=MappingProxyType(dict(
            transmit_buffer=0x01DF3CC0, receive_ring=0x01DEB440, producer_index=0x00379E4C,
            consumer_index=0x00379E50, queued_count=0x00379E54, readiness_state=0x00379E44,
            published_node=0x00379EAC, link_object=0x01DE8600, io_pointer=0x01925AA8,
            io_type=0x01925AAC, cabinet=0x01925934, node_patch=0x0020829C)),
        signatures=((0x0020829C, 0x3042003F), (0x00100300, 0x0C094B54), (0x00100308, 0x0C093954),
                    (0x0024E6C8, 0x90258B38), (0x00252D98, 0x0C0820A4)))),
})
TIMING = MappingProxyType(dict(idle_poll_seconds=.0005, signature_check_seconds=1,
                               stats_seconds=10, node_publish_timeout_seconds=3))


def fingerprint(p):
    """Return 'jp' / 'ex' / 'us' for a running NM00012 guest, or None.
    The node-getter word may hold this engine's own patch (li v0,1)."""
    for region, v in VARIANTS.items():
        addrs = tuple(a for a, _ in v['signatures'])
        got = p.words(addrs)
        want = tuple(w for _, w in v['signatures'])
        if got == want or (got[0] == NODE_ONE and got[1:] == want[1:]):
            return region
    return None


def valid_group(data):
    if len(data) != RECORD * GROUP:
        return False
    for i in range(GROUP):
        r = data[i * RECORD:(i + 1) * RECORD]
        if r[1] != i or r[491] != (1 + sum(r[2:491])) % 256:
            return False
    return True


def link_as(p, m):
    """1 (LEFT) or 2 (RIGHT), as the game's own getter reads it."""
    ptr, typ = p.words((m['io_pointer'], m['io_type']))
    typ &= 0xFF
    if not 0x00100000 <= ptr < 0x02000000:
        raise RuntimeError('TC3 I/O board not initialised yet')
    half = (p.read(ptr + 0x10) >> 16) & 0xFFFF
    bit = 0x40 if typ == 1 else 0x80
    return 2 if half & bit else 1


def load_profile(path, d):
    """Schema 8 is pinned to the three TC3LOAD builds and their recovered maps."""
    from protocol_registry import Protocol, keys, integer, require, string
    keys(d, 'schema_version id title revision engine nodes variants notes', 'protocol')
    integer(d['schema_version'], 8, 8, 'schema_version')
    require(d['id'] == PROFILE_ID and d['engine'] == ENGINE, 'unqualified TC3 arcade profile')
    integer(d['nodes'], 2, 2, 'nodes')
    title = string(d['title'], r'[^\x00-\x1f\x7f]{1,160}', 'title')
    rev = d['revision']; keys(rev, 'serial crc version elf', 'revision')
    require(rev == {'serial': 'NM00012', 'crc': '00000000', 'version': '', 'elf': 'TC3LOAD'},
            'unqualified TC3 revision')
    var = d['variants']
    require(isinstance(var, dict) and set(var) == set(VARIANTS), 'TC3 variants must be jp ex us')
    for region, v in var.items():
        ref = VARIANTS[region]
        keys(v, 'dongle letters elf_sha256 memory signatures', f'variant {region}')
        require(v['dongle'] == ref['dongle'] and v['letters'] == ref['letters']
                and v['elf_sha256'].lower() == ref['elf_sha256'], f'unqualified TC3 {region} build')
        require({k: int(x, 16) for k, x in v['memory'].items()} == dict(ref['memory']),
                f'unqualified TC3 {region} memory map')
        require(tuple((int(s['address'], 16), int(s['word'], 16)) for s in v['signatures'])
                == ref['signatures'], f'unqualified TC3 {region} fingerprint')
    notes = d['notes']; keys(notes, 'scope source commands evidence limitations', 'notes')
    sigs = tuple(s for v in VARIANTS.values() for s in v['signatures'])
    return Protocol(path, d['id'], title, (SERIAL, '00000000', ''), ENGINE, 2, sigs,
                    MappingProxyType({}), MappingProxyType(dict(record_bytes=RECORD, records_per_group=GROUP,
                                                               ring_entries=RING)),
                    MappingProxyType({}), TIMING, MappingProxyType(dict(notes)))


class TC3SessionUncertain(RuntimeError):
    """The node patch could not be confirmed restored; restart the VM."""


class TC3LinkRelay:
    def __init__(self, emit=print):
        self.emit = emit
        self.region = None
        self.m = None
        self.patched = None
        self.last = [None, None]
        self.stats = [dict(captured=0, delivered=0, skipped_busy=0, invalid=0) for _ in range(2)]

    def guard(self, p, signatures=True):
        identity, status = p.info()
        if identity[0] != SERIAL or status != 0:
            raise RuntimeError(f'TC3 identity/status changed: {identity} status {status}')
        if signatures and fingerprint(p) != self.region:
            raise RuntimeError('TC3 fingerprint changed (different build or reset)')

    def order(self, a, b):
        if endpoint_key(a.endpoint) == endpoint_key(b.endpoint):
            raise RuntimeError('Duplicate TC3 endpoints')
        regions = []
        for p in (a, b):
            identity, status = p.info()
            if identity[0] != SERIAL or status != 0:
                raise RuntimeError(f'{p.endpoint}: not a running NM00012 guest {identity}')
            regions.append(fingerprint(p))
        if None in regions:
            raise RuntimeError(f'TC3LOAD not recognised yet {regions} (still booting, or unknown build)')
        if regions[0] != regions[1]:
            raise RuntimeError(f'TC3 builds differ {regions}: JP, EX and US cannot link (stream letters)')
        self.region = regions[0]; self.m = VARIANTS[self.region]['memory']
        sides = [link_as(p, self.m) for p in (a, b)]
        if sorted(sides) != [1, 2]:
            raise RuntimeError(f'TC3 LINK AS not complementary {sides}: tick JVS Controls > '
                               '"Link as 2P (right side)" on exactly one cabinet')
        for p in (a, b):
            if p.read(self.m['cabinet']) >> 16 != 0:
                raise RuntimeError('TC3 TEST MODE > CABINET must be LINKED on both')
        return (a, b) if sides[0] == 1 else (b, a)

    def ready(self, cabs, sample=.15):
        tx = self.m['transmit_buffer']
        first = [p.block(tx, RECORD * GROUP) for p in cabs]
        time.sleep(sample)
        second = [p.block(tx, RECORD * GROUP) for p in cabs]
        return all(valid_group(x) and valid_group(y) and x != y for x, y in zip(first, second))

    def bind(self, right):
        m = self.m
        word, node = right.words((m['node_patch'], m['published_node']))
        if word != NODE_ORIGINAL or node != 0:
            raise RuntimeError(f'TC3 node getter not native ({word:#x}, node {node}); restart that VM')
        self.patched = right
        right.write_words([(m['node_patch'], NODE_ONE)])
        if right.read(m['node_patch']) != NODE_ONE:
            raise TC3SessionUncertain('TC3 node patch readback failed')
        until = time.monotonic() + TIMING['node_publish_timeout_seconds']
        while time.monotonic() < until:
            if right.read(m['published_node']) == 1:
                return
            time.sleep(.02)
        raise RuntimeError('TC3 did not publish node 1')

    def unbind(self):
        p, self.patched = self.patched, None
        if p is None:
            return
        try:
            word = p.read(self.m['node_patch'])
            if word == NODE_ONE:
                p.write_words([(self.m['node_patch'], NODE_ORIGINAL)])
                word = p.read(self.m['node_patch'])
            if word != NODE_ORIGINAL:
                raise TC3SessionUncertain(f'node getter reads {word:#x}')
        except (OSError, EOFError, RuntimeError, ValueError, struct.error) as exc:
            raise TC3SessionUncertain(f'{exc}; restart the LINK AS 2 VM before reattaching')

    def step(self, k, src, dst):
        """Deliver the source's current group once, when the destination's
        queue is empty (the game consumes one group per frame)."""
        m = self.m
        data = src.block(m['transmit_buffer'], RECORD * GROUP)
        if data == self.last[k]:
            return False
        if not valid_group(data):
            self.stats[k]['invalid'] += 1
            return False
        q, idx = dst.words((m['queued_count'], m['consumer_index']))
        if q:
            self.stats[k]['skipped_busy'] += 1
            return False
        if not 0 <= idx < RING:
            raise RuntimeError('TC3 invalid ring index')
        self.last[k] = data
        cmds = [(m['receive_ring'] + ((idx + i) % RING) * RECORD + j,
                 int.from_bytes(data[i * RECORD + j:i * RECORD + j + 4], 'little'))
                for i in range(GROUP) for j in range(0, RECORD, 4)]
        cmds += [(m['producer_index'], (idx + GROUP) % RING), (m['queued_count'], GROUP)]
        dst.call(b''.join(W(a, v) for a, v in cmds))
        self.stats[k]['delivered'] += 1
        return True

    def summary(self, cabs):
        out = []
        for p in cabs:
            g, node, st, fl = p.words((self.m['readiness_state'], self.m['published_node'],
                                       self.m['link_object'], self.m['link_object'] + 4))
            out.append(dict(link=g, node=node, obj=st, flags=hex(fl)))
        return out

    def run(self, a, b, shutdown, deadline):
        emit = self.emit
        cabs = self.order(a, b)
        emit(f'TC3 [{self.region.upper()}]: LINK AS 1 = {cabs[0].endpoint}  LINK AS 2 = {cabs[1].endpoint}', flush=True)
        while not self.ready(cabs):
            if shutdown.is_set() or time.monotonic() >= deadline:
                return
            emit('TC3: waiting for both games to stage link groups; no writes', flush=True)
            shutdown.wait(1)
            cabs = self.order(*cabs)
        try:
            self.bind(cabs[1])
            emit(f'ACTIVE: Time Crisis 3 [{self.region.upper()}] experimental i.LINK relay (node 1 on LINK AS 2)', flush=True)
            next_check = next_stats = 0
            while not shutdown.is_set() and time.monotonic() < deadline:
                now = time.monotonic()
                if now >= next_check:
                    for p in cabs:
                        self.guard(p)
                    next_check = now + TIMING['signature_check_seconds']
                if now >= next_stats:
                    emit('TC3 STATS', self.summary(cabs), self.stats, flush=True)
                    next_stats = now + TIMING['stats_seconds']
                moved = False
                for k, (src, dst) in enumerate(((cabs[0], cabs[1]), (cabs[1], cabs[0]))):
                    moved |= self.step(k, src, dst)
                if not moved:
                    shutdown.wait(TIMING['idle_poll_seconds'])
        finally:
            try:
                self.unbind()
            finally:
                emit('TC3 SESSION', dict(zip(('LEFT->RIGHT', 'RIGHT->LEFT'), self.stats)), flush=True)


def cli(argv, client_factory):
    """pine_link.py --tc3-link ENDPOINT_A ENDPOINT_B [--seconds N] [--protocol-dir DIR]"""
    import argparse
    import signal
    import threading
    from pathlib import Path
    from protocol_registry import scan
    from pine_config import DEFAULT_PROTOCOLS
    parser = argparse.ArgumentParser(prog='pine_link.py --tc3-link', description=cli.__doc__)
    parser.add_argument('endpoints', nargs=2)
    parser.add_argument('--seconds', type=float, default=None)
    parser.add_argument('--protocol-dir', default=DEFAULT_PROTOCOLS)
    args = parser.parse_args(argv)
    registry = scan(Path(args.protocol_dir))
    protocol = registry.entries.get((SERIAL, '00000000', ''))
    if protocol is None or protocol.engine != ENGINE:
        print('TC3 PROFILE MISSING OR REJECTED:', *registry.issues, flush=True)
        return 2
    shutdown = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: shutdown.set())
    deadline = time.monotonic() + args.seconds if args.seconds is not None else float('inf')
    clients = [client_factory(e) for e in args.endpoints]
    try:
        while not shutdown.is_set() and time.monotonic() < deadline:
            relay = TC3LinkRelay()
            try:
                relay.run(*clients, shutdown, deadline)
            except TC3SessionUncertain as exc:
                print('TC3 SESSION UNCONFIRMED:', exc, flush=True)
                return 1
            except (OSError, EOFError, RuntimeError, ValueError, struct.error) as exc:
                print('TC3 WAITING:', exc, flush=True)
                shutdown.wait(2)
    finally:
        for c in clients:
            c.close()
    print('PiNE.LINK TC3 stopped', flush=True)
    return 0
