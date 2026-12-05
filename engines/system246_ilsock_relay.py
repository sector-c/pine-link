"""Experimental Ridge Racer V Arcade Battle (NM00001) i.LINK relay.

Qualified START revisions: RRV3 Ver. A (live-tested), RRV1 Ver. A (same
addresses), RRV1 Ver. B and RRV2 Ver. B (data +0x180); see REVISIONS. The
addresses below are those of the A builds.

Game-layer EE memory relay between two local PCSX2x6 System 246 VMs. It is not
an IEEE 1394 or ILSOCK emulator, and it installs no guest code.

Recovered transport (START ELF, EE VA = file offset + 0x1FF000):

* The game sends one 0x120-byte datagram per update from 0x01F32018
  (transmit/timeout update 0x227910, called each frame by 0x228040).
* The native receive thread 0x227590 stores each received datagram in a
  600-entry ring at 0x01F32204 (stride 0x1EC), bumps the rx counter
  0x01F2FF74, records three words of bookkeeping and finally the producer
  index 0x01F7A324. The main thread drains the ring through 0x227A90
  (consumer index 0x01F7A328).
* In SINGLE (transport state 0) the thread uses recvfrom; a datagram from a
  different address makes it store the peer address and set CONNECT (1).
  The transmitter then announces itself (header type 2) and enters SYNC (3).

Under PCSX2x6 the ILSOCK receive never completes, so the receive thread stays
parked inside the IOP call and never writes the ring. This engine does
exactly what that thread would have done for each datagram that the peer's
game staged, in the same order, with the producer index written last in the
same PINE batch.

Two values must differ between the cabinets, as they would on real i.LINK:
the saved PCB ID (operator setting, GAME OPTIONS > PCB ID 1/2) and the local
i.LINK node ID that the game read from the IOP. Under emulation both nodes
report 0, so for the PCB-ID-2 console the engine writes node 1 into the two
data words that hold it (checked before write, verified, restored to 0 on
close). No instruction is modified.
"""
import struct
import time
from types import MappingProxyType
from typing import NamedTuple
from pine_sol import P, W
from virtual_nodes import endpoint_key

ENGINE = 'system246-ilsock-relay-v1'
PROFILE_ID = 'namco.rrv.nm00001'
IDENTITY = ('nm00001', '00000000', '')

# Transport map of the A builds (RRV3 Ver. A, RRV1 Ver. A). The B builds
# (RRV1 Ver. B, RRV2 Ver. B) have the same transport code and structure
# layout with every data address here 0x180 higher; see Revision.data_shift.
MEMORY = MappingProxyType({
    'transport_state': 0x01F2FF70,
    'rx_count': 0x01F2FF74,
    'peer_heard': 0x01F2FF80,
    'loss_counter': 0x01F2FF84,
    'local_guid': 0x01F2FF94,
    'socket_ids': 0x01F2FF9C,
    'peer_address': 0x01F2FFBC,
    'node_cache': 0x01F32010,
    'transmit_message': 0x01F32018,
    'receive_ring': 0x01F32204,
    'producer_index': 0x01F7A324,
    'consumer_index': 0x01F7A328,
    'last_peer_word1': 0x01F7A330,
    'last_peer_word4': 0x01F7A338,
    'last_peer_word15': 0x01F7A33C,
    'node_rpc_buffer': 0x00419980,
    'active_side': 0x01F0C9FC,
    'saved_side': 0x01F28BB8,
})


class Revision(NamedTuple):
    key: str
    label: str
    region: str
    elf_sha256: str
    data_shift: int
    signatures: tuple
    memory: MappingProxyType


def _shifted(delta):
    return MappingProxyType({k: v + delta for k, v in MEMORY.items()})


# Original instruction words: the receive thread, transmitter, per-frame link
# service, node-ID readers, the loss timeout, and one word that tells the
# revisions with the same transport apart (link start-up writes 1 to the
# settings word +0x40 on export builds, 0 on Japan builds). RRV3 Ver. A was
# re-read live on both VMs; the others come from the disassembly of their
# START, aligned function by function against RRV3 Ver. A.
REVISIONS = (
    Revision('rrv3a', 'RRV3 Ver. A', 'region 3 (export)',
             'edeca30be7b6c7d219dfc5ae8dde6ba2ca477a6466398bb29467b63d28741971', 0, (
                 (0x0022728C, 0x8C629980),  # node getter: lw v0,-0x6680(v1)  (0x419980)
                 (0x00227294, 0x3042003F),  # node getter: andi v0,v0,0x3f
                 (0x00227620, 0x0C089BB4),  # rx thread SYNC: jal recv 0x226ED0
                 (0x00227704, 0x0C089BFA),  # rx thread SINGLE: jal recvfrom 0x226FE8
                 (0x002277F0, 0xAE0220B0),  # rx thread: sw v0,0x20b0(s0) node cache
                 (0x00227868, 0x8C622010),  # collision fallback: lw v0,0x2010(v1)
                 (0x002279C0, 0x0C089B40),  # transmitter: jal send-nowait 0x226D00
                 (0x00227A4C, 0x2843012C),  # loss timeout: slti v1,v0,300
                 (0x00227CC4, 0xACA823C8),  # consumer: sw t0,0x23c8(a1)
                 (0x00228078, 0x0C089EA4),  # link service: jal dequeue 0x227A90
                 (0x00228094, 0x0C089E2E),  # link service: jal payload stage 0x2278B8
                 (0x002280AC, 0x0C089E44),  # link service: jal transmit 0x227910
                 (0x002290C0, 0xAC850040),  # link start-up: sw a1(=1),0x40(a0)  export
             ), MEMORY),
    Revision('rrv1a', 'RRV1 Ver. A', 'Japan',
             'f6fbbcfe5eaa864bf42f1d0c0ef51a3e849e0ae69e3a23eb99f68ae97c5e2f15', 0, (
                 (0x0022728C, 0x8C629980),
                 (0x00227294, 0x3042003F),
                 (0x00227620, 0x0C089BB4),
                 (0x00227704, 0x0C089BFA),
                 (0x002277F0, 0xAE0220B0),
                 (0x00227868, 0x8C622010),
                 (0x002279C0, 0x0C089B40),
                 (0x00227A4C, 0x2843012C),
                 (0x00227CC4, 0xACA823C8),
                 (0x00228078, 0x0C089EA4),
                 (0x00228094, 0x0C089E2E),
                 (0x002280AC, 0x0C089E44),
                 (0x002290C0, 0xAE040058),  # link start-up: sw a0,0x58(s0) (stores 0 to +0x40 earlier)  Japan
             ), MEMORY),
    Revision('rrv1b', 'RRV1 Ver. B', 'Japan',
             'b76a3fe3b39c2eb73b2f59fbd4fa54027132a2725d78db6b3c4bc83b379b46d6', 0x180, (
                 (0x002272B4, 0x8C629B00),  # node getter: lw v0,-0x6500(v1)  (0x419B00)
                 (0x002272BC, 0x3042003F),
                 (0x00227648, 0x0C089BBE),  # jal recv 0x226EF8
                 (0x0022772C, 0x0C089C04),  # jal recvfrom 0x227010
                 (0x00227818, 0xAE0220B0),
                 (0x00227890, 0x8C622190),  # lw v0,0x2190(v1)  node cache 0x01F32190
                 (0x002279E8, 0x0C089B4A),  # jal send-nowait 0x226D28
                 (0x00227A74, 0x2843012C),
                 (0x00227CEC, 0xACA823C8),
                 (0x002280A8, 0x0C089EAE),  # jal dequeue 0x227AB8
                 (0x002280C4, 0x0C089E38),  # jal payload stage 0x2278E0
                 (0x002280DC, 0x0C089E4E),  # jal transmit 0x227938
                 (0x00229134, 0xAC440010),  # link start-up: sw a0,0x10(v0)  Japan
             ), _shifted(0x180)),
    Revision('rrv2b', 'RRV2 Ver. B', 'export',
             'c2152d400955b4224d5969d20a7c9653e0367423e6e91ee984918d9b18f90268', 0x180, (
                 (0x002272B4, 0x8C629B00),
                 (0x002272BC, 0x3042003F),
                 (0x00227648, 0x0C089BBE),
                 (0x0022772C, 0x0C089C04),
                 (0x00227818, 0xAE0220B0),
                 (0x00227890, 0x8C622190),
                 (0x002279E8, 0x0C089B4A),
                 (0x00227A74, 0x2843012C),
                 (0x00227CEC, 0xACA823C8),
                 (0x002280A8, 0x0C089EAE),
                 (0x002280C4, 0x0C089E38),
                 (0x002280DC, 0x0C089E4E),
                 (0x00229134, 0x2610CB20),  # link start-up: addiu s0,s0,-0x34e0  export (writes 1 to +0x40)
             ), _shifted(0x180)),
)
BY_KEY = MappingProxyType({r.key: r for r in REVISIONS})
# Kept for callers that only know the first qualified build.
SIGNATURES = REVISIONS[0].signatures
ELF_SHA256 = REVISIONS[0].elf_sha256

PACKET = MappingProxyType({
    'message_bytes': 0x120, 'header_bytes': 0x14, 'payload_bytes': 0x10C,
    'ring_entries': 600, 'ring_stride': 0x1EC,
    'frame_word': 1, 'payload_frame_word': 12, 'payload_command_halfword': 0x14,
})
NODE_WORDS = ('node_rpc_buffer', 'node_cache')
STATES = (0, 1, 3)  # SINGLE, CONNECT, SYNC; nothing in START writes 2
GSRESET = 6
TEAR_RETRIES = 3      # re-reads of a datagram caught mid-staging before giving up
INPUT_HISTORY = 4     # control frames repeated in every payload (+0x24, 4 x 8 bytes)
STALL_GAP = 600       # gaps skipping this many frames (10 s) or more are reported as stalls
WORDS = PACKET['message_bytes'] // 4


def load_profile(path, d):
    """Schema 6 is pinned to the qualified executables and their recovered maps."""
    from protocol_registry import Protocol, keys, integer, require, address, word, number, string
    keys(d, 'schema_version id title revision engine nodes revisions memory packet node_assignment timing notes', 'protocol')
    integer(d['schema_version'], 6, 6, 'schema_version')
    require(d['id'] == PROFILE_ID and d['engine'] == ENGINE, 'unqualified System 246 i.LINK profile')
    integer(d['nodes'], 2, 2, 'nodes')
    title = string(d['title'], r'[^\x00-\x1f\x7f]{1,160}', 'title')
    rev = d['revision']; keys(rev, 'serial crc version elf', 'revision')
    require(all(isinstance(rev[k], str) for k in rev), 'invalid revision')
    identity = tuple(rev[k].lower() for k in ('serial', 'crc', 'version'))
    require(identity == IDENTITY and rev['elf'] == 'START', 'unqualified RRV identity')
    m = d['memory']; keys(m, ' '.join(MEMORY), 'memory')
    require({k: address(v, k) for k, v in m.items()} == dict(MEMORY), 'unqualified RRV memory map')
    revs = d['revisions']
    require(isinstance(revs, list) and len(revs) == len(REVISIONS), 'RRV revisions required')
    for r, known in zip(revs, REVISIONS):
        keys(r, 'key label region elf_sha256 data_shift signatures', 'revisions[]')
        require(isinstance(r['elf_sha256'], str) and isinstance(r['data_shift'], str),
                'invalid RRV revision entry')
        require((r['key'], r['label'], r['region'], r['elf_sha256'].lower(), address(r['data_shift'], 'data_shift'))
                == (known.key, known.label, known.region, known.elf_sha256, known.data_shift),
                f'unqualified RRV revision {r.get("key")!r}')
        sigs = r['signatures']
        require(isinstance(sigs, list) and len(sigs) == len(known.signatures), 'RRV signatures required')
        signatures = []
        for s in sigs:
            keys(s, 'address word', 'signature')
            signatures.append((address(s['address'], 'signature address'), word(s['word'], 'signature word')))
        require(tuple(signatures) == known.signatures, f'unqualified RRV signatures ({known.label})')
    p = d['packet']; keys(p, ' '.join(PACKET), 'packet')
    for k, v in PACKET.items():
        integer(p[k], v, v, k)
    n = d['node_assignment']; keys(n, 'type side_word node_words ids_by_side', 'node_assignment')
    require(n['type'] == 'ee-data-word-v1' and n['side_word'] == 'active_side'
            and n['node_words'] == list(NODE_WORDS) and n['ids_by_side'] == [0, 1],
            'RRV node assignment must be the verified data-word binding')
    t = d['timing']; keys(t, 'idle_poll_seconds signature_check_seconds stats_seconds', 'timing')
    timing = {k: number(v, .001, 60, k) for k, v in t.items()}
    notes = d['notes']; keys(notes, 'scope source commands evidence limitations', 'notes')
    for k in ('scope', 'source', 'evidence', 'limitations'):
        require(isinstance(notes[k], str), f'notes.{k}: expected text')
    require(isinstance(notes['commands'], list) and all(isinstance(v, str) for v in notes['commands']),
            'notes.commands: expected text list')
    # signatures carries the qualified Revision records: the relay picks the
    # one whose words the running guest holds, never a generic word list.
    return Protocol(path, d['id'], title, identity, ENGINE, 2, REVISIONS, MEMORY, PACKET,
                    MappingProxyType(dict(n, node_words=tuple(n['node_words']), ids_by_side=(0, 1))),
                    MappingProxyType(timing), MappingProxyType(dict(notes, commands=tuple(notes['commands']))))


class RRVSessionUncertain(RuntimeError):
    """Node words could not be confirmed restored; restart both VMs."""


class RRVLinkRelay:
    def __init__(self, protocol=None):
        self.protocol = protocol
        self.t = dict(protocol.timing) if protocol else dict(
            idle_poll_seconds=.002, signature_check_seconds=1, stats_seconds=10)
        self.rev = None        # Revision both guests run, set by order()
        self.m = MEMORY
        self.bound = []        # (client, node) pairs whose node words we wrote
        self.rebinds = 0
        self.last = [None, None]
        self.stats = [dict(captured=0, torn=0, delivered=0, ring_full=0, discovered=0, gsreset=0,
                           missed=0, max_gap=0, input_gaps=0, stalls=0, max_stall=0, resets=0)
                      for _ in range(2)]
        self.rate_mark = [None, None]  # (monotonic time, last frame) per sender at the previous stats line

    # ---- checks -------------------------------------------------------
    @staticmethod
    def holds(p, rev):
        got = p.call(b''.join(P(a) for a, _ in rev.signatures))
        return got == struct.pack('<%dI' % len(rev.signatures), *(w for _, w in rev.signatures))

    def identify(self, p):
        """Return the one qualified revision whose words this guest holds, or raise."""
        if p.info() != (IDENTITY, 0):
            raise RuntimeError('RRV identity/status changed (expected running nm00001)')
        found = [r for r in REVISIONS if self.holds(p, r)]
        if len(found) != 1:
            raise RuntimeError('RRV instruction signatures match no qualified START '
                               '(RRV3 Ver. A, RRV1 Ver. A, RRV1 Ver. B, RRV2 Ver. B)')
        return found[0]

    def guard(self, p, signatures=True):
        if p.info() != (IDENTITY, 0):
            raise RuntimeError('RRV identity/status changed (expected running nm00001)')
        if signatures and not self.holds(p, self.rev):
            raise RuntimeError(f'RRV instruction signature mismatch (no longer {self.rev.label} START?)')

    def transport(self, p):
        m = self.m
        state, prod, cons = p.words((m['transport_state'], m['producer_index'], m['consumer_index']))
        if state not in STATES or prod >= PACKET['ring_entries'] or cons >= PACKET['ring_entries']:
            raise RuntimeError(f'RRV unsafe transport state: state={state} prod={prod} cons={cons}')
        return state, prod, cons

    def order(self, a, b):
        """Return the clients in PCB-ID order (side 0 first), or raise."""
        if endpoint_key(a.endpoint) == endpoint_key(b.endpoint):
            raise RuntimeError('Duplicate RRV endpoints')
        revs = [self.identify(p) for p in (a, b)]
        if revs[0] != revs[1]:
            raise RuntimeError(f'RRV revisions differ ({revs[0].label} / {revs[1].label}): '
                               'link two cabinets running the same START')
        if self.bound and revs[0] != self.rev:
            raise RuntimeError('RRV revision changed while node words are bound')
        self.rev, self.m = revs[0], revs[0].memory
        sides = []
        for p in (a, b):
            self.transport(p)
            sides.append(p.read(self.m['active_side']))
        if sorted(sides) != [0, 1]:
            raise RuntimeError(f'RRV PCB IDs not complementary {sides}: set GAME OPTIONS > PCB ID '
                               '1 (LEFT) on one cabinet and 2 (RIGHT) on the other')
        return (a, b) if sides[0] == 0 else (b, a)

    def ready(self, pcbs, sample=.25):
        """Both games have run Init_ilink (three ILSOCK sockets 0,1,2 and a GUID)
        and their per-frame link service is staging new datagrams. Init clears the
        whole transport block, so nothing may be written before this holds."""
        m = self.m
        def snap(p):
            s0, s1, s2, g0, g1 = p.words((m['socket_ids'], m['socket_ids'] + 4, m['socket_ids'] + 8,
                                          m['local_guid'], m['local_guid'] + 4))
            frame = p.read(m['transmit_message'] + 4 * PACKET['frame_word'])
            return (s0, s1, s2) == (0, 1, 2) and (g0 or g1), frame
        first = [snap(p) for p in pcbs]
        time.sleep(sample)
        second = [snap(p) for p in pcbs]
        return all(a[0] and b[0] and a[1] != b[1] for a, b in zip(first, second))

    def rebind_if_cleared(self):
        """A guest re-init (reset, test-mode exit) clears the node cache; bind again."""
        for p, node in self.bound:
            cur = self.node_words(p)
            if cur == (node, node):
                continue
            if any(c not in (0, node) for c in cur):
                raise RuntimeError(f'RRV node words changed by guest: {cur}')
            p.write_words([(self.m[k], node) for k in NODE_WORDS])
            if self.node_words(p) != (node, node):
                raise RRVSessionUncertain('RRV node re-binding readback failed')
            self.rebinds += 1

    # ---- node binding ---------------------------------------------------
    def node_words(self, p):
        return p.words(tuple(self.m[k] for k in NODE_WORDS))

    def bind(self, pcbs):
        if self.rev is None:
            pcbs = self.order(*pcbs)
        for node, p in enumerate(pcbs):
            cur = self.node_words(p)
            if node == 0:
                if any(cur):
                    raise RuntimeError(f'RRV PCB 1 node words not native 0: {cur}')
                continue
            if any(c not in (0, node) for c in cur):
                raise RuntimeError(f'RRV PCB 2 node words unexpected: {cur}')
            self.bound.append((p, node))
            p.write_words([(self.m[k], node) for k in NODE_WORDS])
            if self.node_words(p) != (node, node):
                raise RRVSessionUncertain('RRV node binding readback failed')

    def unbind(self):
        problems = []
        while self.bound:
            p, node = self.bound.pop()
            try:
                self.guard(p)
                cur = self.node_words(p)
                if cur == (node, node):
                    p.write_words([(self.m[k], 0) for k in NODE_WORDS])
                    if self.node_words(p) != (0, 0):
                        problems.append('restore readback failed')
                elif cur != (0, 0):
                    problems.append(f'node words changed by guest {cur}; left alone')
            except (OSError, EOFError, RuntimeError, ValueError, struct.error) as exc:
                problems.append(str(exc))
        if problems:
            raise RRVSessionUncertain('; '.join(problems) + '; restart both VMs before reattaching')

    # ---- relay ----------------------------------------------------------
    def capture(self, k, p):
        """Return the next staged datagram once, or None.

        The game stages one datagram per frame and overwrites it the next
        frame, so a datagram not read within one frame is gone. Each payload
        carries the sender's last four frames of control records (+0x24, four
        8-byte entries from its 60-frame history), so up to three missed
        datagrams in a row cost nothing, but four or more lose control frames
        for good and the two simulations drift apart. Only the frame word is
        read until it changes; then the message is read until two samples
        agree, within the same frame."""
        tx = self.m['transmit_message']
        fw = PACKET['frame_word']
        if p.read(tx + 4 * fw) == self.last[k]:
            return None
        addrs = tuple(range(tx, tx + PACKET['message_bytes'], 4))
        a = p.words(addrs)
        for _ in range(TEAR_RETRIES):
            b = p.words(addrs)
            # Stable, and the header frame word matches the payload's own.
            if a == b and a[fw] == a[PACKET['payload_frame_word']]:
                break
            self.stats[k]['torn'] += 1
            a = b
        else:
            return None
        frame = a[fw]
        s = self.stats[k]
        if self.last[k] is not None:
            if frame > self.last[k]:
                gap = frame - self.last[k] - 1
                if 0 < gap < STALL_GAP:
                    s['missed'] += gap
                    s['max_gap'] = max(s['max_gap'], gap)
                    if gap >= INPUT_HISTORY:
                        s['input_gaps'] += 1
                elif gap >= STALL_GAP:
                    # Too long to call a burst loss, but it may still be one
                    # (a relay or PINE stall); never fold it into "no gap".
                    s['stalls'] += 1
                    s['max_stall'] = max(s['max_stall'], gap)
            else:
                s['resets'] += 1      # the game's frame counter went back
                self.rate_mark[k] = None   # no fps across a reset
        self.last[k] = frame
        self.stats[k]['captured'] += 1
        return a

    def deliver(self, src, dst, j, words):
        """Do what the native receive thread does for one datagram."""
        m = self.m
        state, prod, cons = self.transport(dst)
        n = PACKET['ring_entries']
        if (prod + 1) % n == cons:
            self.stats[j]['ring_full'] += 1
            return False
        rxcnt = dst.read(m['rx_count'])
        cmds = []
        if state == 0:
            guid = src.words((m['local_guid'], m['local_guid'] + 4))
            cmds += [W(m['peer_address'], guid[0]), W(m['peer_address'] + 4, guid[1])]
            self.stats[j]['discovered'] += 1
        base = m['receive_ring'] + prod * PACKET['ring_stride']
        cmds += [W(base + 4 * i, v) for i, v in enumerate(words)]
        command = words[PACKET['payload_command_halfword'] // 4] & 0xFFFF
        cmds += [W(m['rx_count'], (rxcnt + 1) & 0xFFFFFFFF), W(m['last_peer_word1'], words[1]),
                 W(m['last_peer_word4'], words[4]), W(m['last_peer_word15'], words[15])]
        if state == 0:
            cmds.append(W(m['transport_state'], 1))
        elif command == GSRESET:
            # The native thread also resets its GS here; only the state is reproduced.
            self.stats[j]['gsreset'] += 1
            cmds.append(W(m['transport_state'], 3))
        cmds.append(W(m['producer_index'], (prod + 1) % n))
        dst.call(b''.join(cmds))
        self.stats[j]['delivered'] += 1
        return True

    def run(self, a, b, shutdown, deadline, emit=print):
        pcbs = self.order(a, b)
        emit(f'RRV: {self.rev.label} ({self.rev.region}); '
             f'PCB 1 = {pcbs[0].endpoint}  PCB 2 = {pcbs[1].endpoint}', flush=True)
        while not self.ready(pcbs):
            if shutdown.is_set() or time.monotonic() >= deadline:
                return
            emit('RRV: waiting for both games to finish i.LINK init; no writes', flush=True)
            shutdown.wait(1)
            pcbs = self.order(*pcbs)
        try:
            self.bind(pcbs)
            emit(f'ACTIVE: Ridge Racer V {self.rev.label} experimental i.LINK relay '
                 '(node 1 bound on PCB 2)', flush=True)
            next_check = next_stats = 0
            while not shutdown.is_set() and time.monotonic() < deadline:
                now = time.monotonic()
                if now >= next_check:
                    for p in pcbs:
                        self.guard(p)
                    self.rebind_if_cleared()
                    next_check = now + self.t['signature_check_seconds']
                if now >= next_stats:
                    emit('RRV STATS', self.summary(pcbs), flush=True)
                    next_stats = now + self.t['stats_seconds']
                busy = False
                for k, (src, dst) in enumerate(((pcbs[0], pcbs[1]), (pcbs[1], pcbs[0]))):
                    words = self.capture(k, src)
                    if words is not None:
                        busy = True
                        self.guard(dst, False)
                        self.deliver(src, dst, 1 - k, words)
                # Poll again at once after a delivery. Otherwise sleep briefly
                # with time.sleep: Event.wait rounds to the ~15.6 ms Windows
                # timer, which is about one game frame.
                if not busy:
                    time.sleep(self.t['idle_poll_seconds'])
        finally:
            if any(st['input_gaps'] or st['stalls'] for st in self.stats):
                emit('RRV WARNING: captured stream had gaps of 4+ frames or stalls; '
                     'repeated per-frame records were lost and the races may have drifted apart',
                     flush=True)
            try:
                self.unbind()
            finally:
                emit('RRV SESSION', dict(zip(('PCB1->PCB2', 'PCB2->PCB1'), self.stats)),
                     'node rebinds', self.rebinds, flush=True)

    def summary(self, pcbs):
        m = self.m
        out = []
        for p in pcbs:
            s = p.words((m['transport_state'], m['loss_counter'], m['producer_index'], m['consumer_index']))
            out.append(dict(zip(('state', 'loss', 'prod', 'cons'), s)))
        now = time.monotonic()
        for k, d in enumerate(out):
            # Into this console: datagrams written, ring-full refusals, and the
            # frames of the peer's stream (captured from the other console)
            # that were never seen. fps: this console's own frame counter
            # advance per wall second since the previous stats line.
            st = self.stats[1 - k]
            d.update(rx=self.stats[k]['delivered'], ring_full=self.stats[k]['ring_full'],
                     missed=st['missed'], max_gap=st['max_gap'], input_gaps=st['input_gaps'],
                     stalls=st['stalls'], max_stall=st['max_stall'], resets=st['resets'],
                     fps=self.frame_rate(k, now))
        return out

    def frame_rate(self, k, now):
        frame, mark = self.last[k], self.rate_mark[k]
        self.rate_mark[k] = (now, frame)
        if frame is None or mark is None or mark[1] is None or now <= mark[0] or frame < mark[1]:
            return None
        return round((frame - mark[1]) / (now - mark[0]), 2)


def cli(argv, client_factory):
    """pine_link.py --rrv-link ENDPOINT_A ENDPOINT_B [--seconds N] [--protocol-dir DIR]"""
    import argparse
    import signal
    import threading
    from pathlib import Path
    from protocol_registry import scan
    from pine_config import DEFAULT_PROTOCOLS
    parser = argparse.ArgumentParser(prog='pine_link.py --rrv-link', description=cli.__doc__)
    parser.add_argument('endpoints', nargs=2)
    parser.add_argument('--seconds', type=float, default=None)
    parser.add_argument('--protocol-dir', default=DEFAULT_PROTOCOLS)
    args = parser.parse_args(argv)
    registry = scan(Path(args.protocol_dir))
    protocol = registry.entries.get(IDENTITY)
    if protocol is None or protocol.engine != ENGINE:
        print('RRV PROFILE MISSING OR REJECTED:', *registry.issues, flush=True)
        return 2
    shutdown = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: shutdown.set())
    deadline = time.monotonic() + args.seconds if args.seconds is not None else float('inf')
    clients = [client_factory(e) for e in args.endpoints]
    status = 0
    try:
        relay = RRVLinkRelay(protocol)
        while not shutdown.is_set() and time.monotonic() < deadline:
            try:
                relay.run(*clients, shutdown, deadline)
            except RRVSessionUncertain as exc:
                print('RRV SESSION UNCONFIRMED:', exc, flush=True)
                return 1
            except (OSError, EOFError, RuntimeError, ValueError, struct.error) as exc:
                print('RRV WAITING:', exc, flush=True)
                relay = RRVLinkRelay(protocol)
                shutdown.wait(2)
    finally:
        for c in clients:
            c.close()
    print('PiNE.LINK RRV stopped', flush=True)
    return status
