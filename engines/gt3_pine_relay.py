"""GT3 USA 1.10 i.LINK relay over PINE, with no compiled guest helper.

PCSX2 ships the game's own PDI1394.IRX, which binds PFIM/PFIS and answers the
game, but it never sees another console on the bus. This engine writes what a
real bus would have produced, straight into EE memory:

* Topology: the 0x4C-byte bus status block at s_pdi+0xB8 (own GUID first,
  then the peer's, node count 2, mask 3) plus resetNodes = 2. The game's own
  updateTopology reads it and shows Console IDs 1 and 2.
* Lobby and menu messages: each console's 8-byte sends are seen as pops from
  the head of its message free list (pdi1394_send_msg loops them back), and
  are linked into the peer's channel-1 queue, the same TAILQ the PFWE MESSAGE
  callback would have filled. A thread asleep in pdi1394_wait_event is woken
  through the game's own 180-vblank timeout counter.
* Race frames: the stock IOP answers PFIS with 0x3E0 bytes (own frame in slot
  0, zeros in slots 1..7), which would wipe the peer's frame. One immediate,
  ``addiu t2,zero,0x3E0`` -> ``0x7C`` at the four pdi1394_exchange call sites,
  shrinks the reply to slot 0 only. It is checked before it is written, read
  back, and restored when the race ends or the session stops. The engine
  copies each console's slot 0 into the peer's slot 1.

Nothing is compiled, allocated or injected; the only code write is that one
immediate. Addresses come from the gt3-decomp sources (pdi1394_rpc.c,
T541_pdi1394.cpp, T473_link_session.cpp) and were checked against live memory
on two stock PCSX2 2.x instances (see docs/games/gran-turismo-3/gt3-pine-relay.md).
"""
# SPDX-License-Identifier: GPL-3.0-only
import struct
import time
from types import MappingProxyType

from pine_sol import P
from virtual_nodes import endpoint_key

ENGINE = 'gt3-pine-relay-v1'
PROFILE_ID = 'polyphony.gt3.usa.1.10'
IDENTITY = ('pbpx-95503', '8aa991b0', '1.10')

MEMORY = MappingProxyType({
    'pdi_context': 0x004AB140,       # s_pdi
    'bus_status': 0x004AB1F8,        # s_pdi + 0xB8, 0x4C bytes
    'wait_thread': 0x004AB254,       # s_pdi + 0x114, 0xFFFFFFFF = nobody waiting
    'message_queues': 0x004AB268,    # free list (8) + 8 channels (8 each) + 8 counts
    'message_pool': 0x004AB2D0,      # 32 game message nodes, 16 bytes each
    'spare_pool': 0x004AAF40,        # PFWE receive buffer, never used by the stock IOP
    'vblank_timeout': 0x003532E4,    # pdi1394_wait_event timeout counter
    'link_go': 0x00352C98,
    'reset_nodes': 0x00352CBC,
    'link_sequence': 0x00352CC0,
    'race_enabled': 0x00352CD8,
    'frame_buffer': 0x0049ED40,      # g_linkRecv: 8 slots of 0x7C bytes
})

# The four pdi1394_exchange call sites: addiu t2,zero,0x3E0 (PFIS reply size).
REPLY_SIZE_SITES = (0x0026E9FC, 0x0026EA64, 0x0026EABC, 0x0026EB00)
REPLY_SIZE_ORIGINAL = 0x240A03E0
REPLY_SIZE_ONE_SLOT = 0x240A007C
SIGNATURES = tuple((a, REPLY_SIZE_ORIGINAL) for a in REPLY_SIZE_SITES)

PACKET = MappingProxyType({
    'frame_bytes': 0x7C,
    'command_offset': 0x7B,
    'message_bytes': 8,
    'channel': 1,
    'pool_nodes': 32,
    'spare_nodes': 16,
    'status_bytes': 0x4C,
    'queue_limit': 8,
})
GUIDS = (bytes.fromhex('0800460000000001'), bytes.fromhex('0800460000000002'))
NO_THREAD = 0xFFFFFFFF
KEY_MESSAGE = 0x40          # high nibble of byte 0: controller key state
END_COMMANDS = (0x80, 0x81)  # frame command byte: race END / PAUSE


def load_profile(path, d):
    """Schema 7 is pinned to this one disc revision and its recovered map."""
    from protocol_registry import Protocol, keys, integer, require, address, word, number, string
    keys(d, 'schema_version id title revision engine nodes signatures memory packet timing notes', 'protocol')
    integer(d['schema_version'], 7, 7, 'schema_version')
    require(d['id'] == PROFILE_ID and d['engine'] == ENGINE, 'unqualified GT3 PINE relay profile')
    integer(d['nodes'], 2, 2, 'nodes')
    title = string(d['title'], r'[^\x00-\x1f\x7f]{1,160}', 'title')
    rev = d['revision']; keys(rev, 'serial crc version', 'revision')
    require(all(isinstance(rev[k], str) for k in rev), 'invalid revision')
    identity = tuple(rev[k].lower() for k in ('serial', 'crc', 'version'))
    require(identity == IDENTITY, 'unqualified GT3 revision')
    m = d['memory']; keys(m, ' '.join(MEMORY), 'memory')
    require({k: address(v, k) for k, v in m.items()} == dict(MEMORY), 'unqualified GT3 memory map')
    sigs = d['signatures']
    require(isinstance(sigs, list) and len(sigs) == len(SIGNATURES), 'GT3 signatures required')
    signatures = []
    for s in sigs:
        keys(s, 'address word', 'signature')
        signatures.append((address(s['address'], 'signature address'), word(s['word'], 'signature word')))
    require(tuple(signatures) == SIGNATURES, 'unqualified GT3 signatures')
    p = d['packet']; keys(p, ' '.join(PACKET), 'packet')
    for k, v in PACKET.items():
        integer(p[k], v, v, k)
    t = d['timing']; keys(t, 'idle_poll_seconds signature_check_seconds stats_seconds end_grace_seconds', 'timing')
    timing = {k: number(v, .001, 60, k) for k, v in t.items()}
    notes = d['notes']; keys(notes, 'scope source evidence limitations', 'notes')
    for k in notes:
        require(isinstance(notes[k], str), f'notes.{k}: expected text')
    return Protocol(path, d['id'], title, identity, ENGINE, 2, tuple(signatures), MEMORY, PACKET,
                    MappingProxyType({}), MappingProxyType(timing), MappingProxyType(dict(notes)))


class GT3SessionUncertain(RuntimeError):
    """The reply-size immediate could not be confirmed restored; restart the VM."""


def _words(p, addresses):
    """One PINE exchange for the whole list, so queue snapshots stay coherent."""
    addresses = tuple(addresses)
    raw = p.call(b''.join(P(a) for a in addresses))
    if len(raw) != 4 * len(addresses):
        raise RuntimeError('Unexpected batched word response length')
    return struct.unpack('<%dI' % len(addresses), raw)


def status_block(me, nodes=2):
    """What the IOP would push after a bus reset: own GUID first."""
    order = [me] + [i for i in range(nodes) if i != me]
    block = b''.join(GUIDS[i] for i in order) + bytes(8 * (8 - nodes))
    return block + struct.pack('<iii', nodes, (1 << nodes) - 1, 0)


class Queues:
    """A console's message free list and channel TAILQs, read in one exchange."""
    __slots__ = ('lists', 'counts', 'nodes')

    def __init__(self, lists, counts, nodes):
        self.lists, self.counts, self.nodes = lists, counts, nodes

    @property
    def free(self):
        return self.lists[-1][2]

    def accounted(self):
        return sum(len(seq) for _, _, seq in self.lists.values())


class GT3PineRelay:
    def __init__(self, protocol=None):
        self.protocol = protocol
        self.t = dict(protocol.timing) if protocol else dict(
            idle_poll_seconds=.002, signature_check_seconds=1, stats_seconds=10, end_grace_seconds=4)
        self.m = MEMORY
        self.patched = []          # clients whose reply-size immediate we changed
        self.restoration = None
        self.stats = [dict(sent=0, delivered=0, wakes=0, skipped_keys=0, lost_track=0, repairs=0)
                      for _ in range(2)]
        self.races = 0

    # ---- checks -------------------------------------------------------
    def guard(self, p, *, running=True):
        identity, status = p.info()
        if identity != IDENTITY:
            raise RuntimeError(f'not GT3 USA 1.10: {identity}')
        if status not in ((0,) if running else (0, 1)):
            raise RuntimeError('GT3 VM is not running')
        allowed = (REPLY_SIZE_ORIGINAL, REPLY_SIZE_ONE_SLOT) if p in self.patched else (REPLY_SIZE_ORIGINAL,)
        words = _words(p, REPLY_SIZE_SITES)
        if any(w not in allowed for w in words):
            raise RuntimeError('GT3 PFIS call sites are not original; restart the VM before linking')
        return words

    def queues(self, p):
        m, k = self.m, PACKET
        q, pool, spare = m['message_queues'], m['message_pool'], m['spare_pool']
        addrs = (list(range(q, q + 0x68, 4)) + list(range(pool, pool + 16 * k['pool_nodes'], 4))
                 + list(range(spare, spare + 16 * k['spare_nodes'], 4)))
        raw = struct.pack('<%dI' % len(addrs), *_words(p, addrs))
        head = raw[:0x68]
        nodes = {}
        for base, off, count in ((pool, 0x68, k['pool_nodes']), (spare, 0x68 + 16 * k['pool_nodes'], k['spare_nodes'])):
            for i in range(count):
                o = off + 16 * i
                nodes[base + 16 * i] = (raw[o:o + 8], struct.unpack_from('<II', raw, o + 8))
        u = lambda o: struct.unpack_from('<I', head, o)[0]
        lists = {}
        for c in range(-1, 8):
            h = q if c < 0 else q + 8 + 8 * c
            first, last = u(h - q), u(h - q + 4)
            seq, a = [], first
            while a and len(seq) < 80:
                if a not in nodes:
                    raise RuntimeError('GT3 message list points outside the pool (%x)' % a)
                seq.append(a)
                a = nodes[a][1][0]
            lists[c] = (first, last, seq)
        counts = [u(0x48 + 4 * c) for c in range(8)]
        return Queues(lists, counts, nodes)

    def order(self, a, b):
        if endpoint_key(a.endpoint) == endpoint_key(b.endpoint):
            raise RuntimeError('Duplicate GT3 endpoints')
        return a, b

    def ready(self, a, b):
        """Both games are verified and their message pool is initialised.

        Before the game's pdi1394 init the pool is zero, and nothing here may
        be written: the game would clear it again (or worse, mid-init). Once
        initialised, most of the 32 nodes sit in the free list or a channel; a
        few may be held by a game thread at any moment."""
        pcbs = self.order(a, b)
        for p in pcbs:
            self.guard(p)
            qs = self.queues(p)
            if not qs.free or qs.accounted() < PACKET['pool_nodes'] // 2:
                return False
        return True

    # ---- topology -----------------------------------------------------
    def assert_topology(self, peers, force=False):
        m = self.m
        for i, p in enumerate(peers):
            want = status_block(i)
            if force or p.block(m['bus_status'], len(want)) != want:
                p.write_words([(m['bus_status'] + o, struct.unpack_from('<I', want, o)[0])
                               for o in range(0, len(want), 4)] + [(m['reset_nodes'], 2)])
                print('GT3 TOPOLOGY written', p.endpoint, 'console', i + 1, flush=True)

    # ---- lobby messages -----------------------------------------------
    def deliver(self, p, msg, qs):
        """Link one message into channel 1, using a node from the middle of
        the free list: the game only pushes at the head and takes at the tail,
        so unlinking a node two or more places from both ends cannot race it."""
        m, chan = self.m, PACKET['channel']
        free = qs.free
        if len(free) < 7:
            return None
        k = len(free) // 2
        node, before, after = free[k], free[k - 1], free[k + 1]
        unlink = [(before + 8, after), (after + 12, before + 8)]
        head = m['message_queues'] + 8 + 8 * chan
        _, last, seq = qs.lists[chan]
        m0, m1 = struct.unpack('<II', msg)
        count = m['message_queues'] + 0x48 + 4 * chan
        if not seq:
            p.write_words(unlink + [(node, m0), (node + 4, m1), (node + 8, 0), (node + 12, head),
                                    (head + 4, node + 8), (count, qs.counts[chan] + 1), (head, node)])
        else:
            p.write_words(unlink + [(node, m0), (node + 4, m1), (node + 8, 0), (node + 12, last),
                                    (count, qs.counts[chan] + 1), (head + 4, node + 8), (last, node)])
        return node

    def collect_sends(self, peers, previous, pending):
        """Messages each console sent since the last look, queued for the peer."""
        pool = self.m['message_pool']
        pristine = [pool + 16 * k for k in range(PACKET['pool_nodes'])]
        for i, p in enumerate(peers):
            qs = self.queues(p)
            free, before = qs.free, previous[i]
            previous[i] = free
            if before is None or free == pristine:   # first look, or msg_init rebuilt the pool
                continue
            if free and free[0] in before:
                popped = before[:before.index(free[0])]
            elif not free:
                popped = list(before)
            else:
                popped = list(before)
                self.stats[i]['lost_track'] += 1
            j = 1 - i
            for a in popped:
                msg = qs.nodes[a][0]
                self.stats[i]['sent'] += 1
                if msg[0] & 0xF0 == KEY_MESSAGE and pending[j] and pending[j][-1] == msg:
                    self.stats[i]['skipped_keys'] += 1
                    continue
                pending[j].append(msg)

    def flush(self, peers, pending, shutdown):
        m, chan = self.m, PACKET['channel']
        head = m['message_queues'] + 8 + 8 * chan
        for j, p in enumerate(peers):
            if not pending[j]:
                continue
            qs = self.queues(p)
            seq = qs.lists[chan][2]
            msg = pending[j][0]
            if msg[0] & 0xF0 == KEY_MESSAGE and any(qs.nodes[a][0] == msg for a in seq):
                pending[j].pop(0)          # one copy of an identical key state is enough
                self.stats[j]['skipped_keys'] += 1
                continue
            if len(seq) >= PACKET['queue_limit']:
                continue
            if seq:
                # Prefer the moment the consumer sleeps in pdi1394_wait_event;
                # give it up to 60 ms, then append anyway.
                until = time.monotonic() + .06
                while time.monotonic() < until and not shutdown.is_set():
                    waiter, vbl = _words(p, (m['wait_thread'], m['vblank_timeout']))
                    if waiter != NO_THREAD and vbl < 150:
                        break
                    time.sleep(.001)
                qs = self.queues(p)
            node = self.deliver(p, msg, qs)
            if node is None:
                continue
            pending[j].pop(0)
            self.stats[j]['delivered'] += 1
            after = self.queues(p)
            _, last, seq = after.lists[chan]
            want_last = (seq[-1] + 8) if seq else head
            if last != want_last:
                # The consumer took the old tail while we appended: point the
                # tail back at the real tail, and resend if ours went with it.
                self.stats[j]['repairs'] += 1
                p.write_words([(head + 4, want_last)])
                if node not in seq and last == node + 8:
                    pending[j].insert(0, msg)
                    self.stats[j]['delivered'] -= 1
            if _words(p, (m['wait_thread'],))[0] != NO_THREAD:
                p.write_words([(m['vblank_timeout'], 180)])
                self.stats[j]['wakes'] += 1

    # ---- race frames --------------------------------------------------
    def in_race(self, p):
        en, go = _words(p, (self.m['race_enabled'], self.m['link_go']))
        return bool(en) and go != NO_THREAD

    def set_reply_size(self, peers, on):
        want_from, want_to = ((REPLY_SIZE_ORIGINAL, REPLY_SIZE_ONE_SLOT) if on
                              else (REPLY_SIZE_ONE_SLOT, REPLY_SIZE_ORIGINAL))
        errors = []
        for p in peers:
            try:
                if not on and p not in self.patched:
                    continue
                current = _words(p, REPLY_SIZE_SITES)
                if any(c not in (want_from, want_to) for c in current):
                    raise RuntimeError('unexpected PFIS call-site words %s' % [hex(c) for c in current])
                if on:
                    self.patched.append(p)
                p.write_words([(a, want_to) for a in REPLY_SIZE_SITES])
                if tuple(_words(p, REPLY_SIZE_SITES)) != (want_to,) * len(REPLY_SIZE_SITES):
                    raise RuntimeError('PFIS call-site readback failed')
                if not on:
                    self.patched.remove(p)
            except Exception as exc:
                if on:
                    raise
                errors.append(f'{p.endpoint}: {exc}')
        if errors:
            raise GT3SessionUncertain('; '.join(errors))
        print('GT3 RACE reply-size patch', 'on' if on else 'restored', flush=True)

    def race(self, peers, shutdown, deadline):
        """Copy race frames until both consoles have left the race.

        A console that quits sends END (0x80) in its own frame; the peer only
        sees it if copying continues after the quitter has left, so keep going
        until both are out or end_grace_seconds have passed."""
        m, size, cmd = self.m, PACKET['frame_bytes'], PACKET['command_offset']
        self.races += 1
        self.set_reply_size(peers, True)
        copies, last, one_left = 0, [None, None], None
        commands = 0
        try:
            while not shutdown.is_set() and time.monotonic() < deadline:
                inside = [self.in_race(p) for p in peers]
                if not any(inside):
                    break
                if not all(inside):
                    one_left = one_left or time.monotonic()
                    if time.monotonic() - one_left > self.t['end_grace_seconds']:
                        print('GT3 RACE peer still in race after the other left; ending relay', flush=True)
                        break
                own = [p.block(m['frame_buffer'], size) for p in peers]
                for k, p in enumerate(peers):
                    frame = own[1 - k]
                    if frame != last[k]:
                        p.write_words([(m['frame_buffer'] + size + o, struct.unpack_from('<I', frame, o)[0])
                                       for o in range(0, size, 4)])
                        last[k] = frame
                        if frame[cmd] in END_COMMANDS:
                            commands += 1
                copies += 1
        finally:
            self.set_reply_size(peers, False)
        print('GT3 RACE ended:', copies, 'frame copies,', commands, 'END/PAUSE frames forwarded', flush=True)

    # ---- session ------------------------------------------------------
    def run(self, a, b, shutdown, deadline, emit=print):
        peers = self.order(a, b)
        for p in peers:
            self.guard(p)
        emit('GT3 PINE relay (no compiled helper):', peers[0].endpoint, 'console 1,',
             peers[1].endpoint, 'console 2', flush=True)
        try:
            self.assert_topology(peers, force=True)
            previous, pending = [None, None], [[], []]
            next_check = next_stats = time.monotonic()
            while not shutdown.is_set() and time.monotonic() < deadline:
                now = time.monotonic()
                if now >= next_check:
                    for p in peers:
                        self.guard(p, running=False)
                    self.assert_topology(peers)
                    next_check = now + self.t['signature_check_seconds']
                if not any(pending) and all(self.in_race(p) for p in peers):
                    self.race(peers, shutdown, deadline)
                    previous = [None, None]
                    continue
                self.collect_sends(peers, previous, pending)
                self.flush(peers, pending, shutdown)
                if now >= next_stats:
                    emit('GT3 STATS', self.stats, 'races', self.races,
                         'pending', [len(x) for x in pending], flush=True)
                    next_stats = now + self.t['stats_seconds']
                time.sleep(self.t['idle_poll_seconds'])
        finally:
            try:
                self.set_reply_size(peers, False)
            except GT3SessionUncertain:
                self.restoration = 'unconfirmed'
                raise
            self.restoration = 'confirmed'
