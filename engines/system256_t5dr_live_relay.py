"""Experimental Tekken 5 Dark Resurrection (NM00026) cab -> Live Monitor relay.

Game-layer EE memory relay between two local PCSX2x6 System 256 VMs: one runs
the cabinet game (TED1 dongle, "TED1 Ver.B1"), the other the Tekken Live
Monitor (TEDL dongle, "TEDL Ver.B1"). It is not a TCP/IP or USB-Ethernet
emulator and it installs no guest code.

Recovered transport (unpacked T55GAME in EE RAM, see docs/games/tekken-5/t5dr-live-relay.md):

* Tekken 5 DR has no cabinet-to-cabinet versus link; versus is two players on
  one board. Its network (INET + AN986 USB-Ethernet) carries Tekken-Net, ALL.Net
  and the Live Monitor feed. The feed is one TCP stream to port 10009: the cab
  is the client, the monitor the server.
* Under PCSX2x6 no network interface exists, so the cab's socket() fails and the
  monitor's listen never accepts.
* Cab: a VS game opens the relay manager (0x411830). It waits (state 2) for the
  connect-result callback 0x1d77a0 to set the connected word (client +0x23e90),
  then queues PInfo/Stage/Char/Round/Event/Sync records, packs them into four
  0x8010-byte batches and asks the client thread (state word +0x10ec must be 4)
  to send one. The send-complete callback 0x1d77f8 retires a batch. Any reply
  from the monitor reaches the receive callback 0x1d7850, which only zeroes a
  600-frame watchdog (manager +0x1c64c).
* Monitor: its accept callback 0x1da600 records the connection (server
  +0x49100/+0x49108) and resets the key buffer (0x1d8b50). The receive callback
  0x1da6b0 appends bytes to a ring (server +0x1090: write, read, start, end,
  queued; data at +0x10b4, offsets 0x8000..0x36000), zeroes the monitor's own
  watchdog (manager +0x1c650) and replies with 32 bytes. The monitor's main
  loop parses the ring and plays the fight back.

This engine does what those callbacks would have done, in the same order. The
only other writes are the two "own IP is in 192.168.23.x" words that gate both
relay managers; each is checked to be 0 before it is set to 1, read back, and
put back to 0 on close if it still reads 1.
"""
import struct
import time
from types import MappingProxyType
from pine_sol import P, W
from virtual_nodes import endpoint_key

ENGINE = 'system256-t5dr-live-relay-v1'
PROFILE_ID = 'namco.t5dr.nm00026.live.b1'
SERIAL = 'nm00026'

CAB = MappingProxyType({
    'subnet_flag': 0x035CFC58, 'manager': 0x00411830, 'client': 0x00476FB0,
})
MON = MappingProxyType({
    'subnet_flag': 0x034FBB18, 'manager': 0x00418000, 'server': 0x00434660,
})

# Original instruction words, read from the RAM dumps and re-read live.
CAB_SIGNATURES = (
    (0x001B1E84, 0x8C8E10EC),  # send request: lw t6,0x10ec(a0) (client state must be 4)
    (0x001B1E14, 0x8C8E10EC),  # send request (batch): same check
    (0x001D78B4, 0x8DCD3E88),  # relay connect state machine: lw t5,0x3e88(t6)
    (0x001D77C8, 0xADCF3E90),  # connect-result callback: sw t7,0x3e90(t6)
    (0x001D7810, 0xADE03E40),  # send-complete callback: sw zero,0x3e40(t7)
    (0x001D81B0, 0x8C963E30),  # batch packer: lw s6,0x3e30(a0)
    (0x001D6988, 0xADEE1830),  # VS-game opener: sw t6,0x1830(t7)
    (0x001B4828, 0xADEEFC58),  # subnet check: sw t6,-0x3a8(t7)
)
MON_SIGNATURES = (
    (0x001DA6C0, 0x25F34660),  # receive callback: addiu s3,t7,0x4660 (server)
    (0x001DA850, 0x25F456F0),  # ring parser: addiu s4,t7,0x56f0 (ring)
    (0x001D955C, 0x0C076A10),  # monitor loop: jal 0x1da840 (parser)
    (0x001DA4B0, 0x24052719),  # listen: addiu a1,zero,0x2719 (port 10009)
)

CLIENT = MappingProxyType({'state': 0x10EC, 'connected': 0x23E90, 'batch_done': 0x3E34,
                           'batch_busy': 0x3E40, 'batch_count': 0x3E50, 'batch_len': 0x3E54,
                           'batch_data': 0x3E58, 'batch_stride': 0x8010, 'batches': 4})
CAB_MANAGER = MappingProxyType({'active': 0x0, 'state': 0x1C618, 'watchdog': 0x1C64C})
SERVER = MappingProxyType({'ring': 0x1090, 'ring_data': 0x10B4, 'handle': 0x49100,
                           'connected': 0x49108, 'accepting': 0x4910C})
MON_MANAGER = MappingProxyType({'play_frame': 0x4, 'recv_frames': 0x189D4, 'mode': 0x1C62C, 'watchdog': 0x1C650, 'accepts': 0x1C658,
                                'keybuf_reset_words': 0x189BC, 'keybuf': 0x189D8,
                                'keybuf_bytes': 0x3C00, 'keybuf_flag': 0x1C644})
# Region index read from the dongle file PS2AC02 at boot (0x134370): 0 JPN,
# 1..3 EXP1..EXP3, 0x80 debug. The cab relay manager only runs in region 0.
# Read only; never written.
CAB_REGION = 0x008C6C04
RING_START, RING_END = 0x8000, 0x36000
CLIENT_IDLE, CLIENT_CONNECTED = 2, 4
CAB_WAIT_CONNECT = 2
MON_LISTENING = 3
WRITE_CHUNK = 0x200   # bytes per PINE write batch while filling the ring


EE_SIZE_S256 = 0x04000000   # System 256 boards carry 64 MiB of EE RAM; the gate words sit above 32 MiB.


def _address(v, where):
    from protocol_registry import word, require
    a = word(v, where)
    require(a % 4 == 0 and 0 <= a <= EE_SIZE_S256 - 4, f'{where}: aligned System 256 EE RAM address required')
    return a


def load_profile(path, d):
    """Schema 9 is pinned to these two executables and their recovered map."""
    from protocol_registry import Protocol, keys, integer, require, word, string, number
    keys(d, 'schema_version id title revision engine nodes roles timing notes', 'protocol')
    integer(d['schema_version'], 9, 9, 'schema_version')
    require(d['id'] == PROFILE_ID and d['engine'] == ENGINE, 'unqualified T5DR live relay profile')
    integer(d['nodes'], 2, 2, 'nodes')
    title = string(d['title'], r'[^\x00-\x1f\x7f]{1,160}', 'title')
    rev = d['revision']; keys(rev, 'serial crc version', 'revision')
    require(all(isinstance(rev[k], str) for k in rev), 'invalid revision')
    identity = tuple(rev[k].lower() for k in ('serial', 'crc', 'version'))
    require(identity[0] == SERIAL, 'unqualified T5DR serial')
    roles = d['roles']; keys(roles, 'cab monitor', 'roles')
    for name, mem, sigs in (('cab', CAB, CAB_SIGNATURES), ('monitor', MON, MON_SIGNATURES)):
        r = roles[name]; keys(r, 'build memory signatures', name)
        string(r['build'], r'[A-Za-z0-9 ._-]{1,32}', f'{name}.build')
        m = r['memory']; keys(m, ' '.join(mem), f'{name}.memory')
        require({k: _address(v, k) for k, v in m.items()} == dict(mem), f'unqualified {name} memory map')
        got = []
        require(isinstance(r['signatures'], list), f'{name}.signatures')
        for s in r['signatures']:
            keys(s, 'address word', 'signature')
            got.append((_address(s['address'], 'signature address'), word(s['word'], 'signature word')))
        require(tuple(got) == sigs, f'unqualified {name} signatures')
    t = d['timing']; keys(t, 'idle_poll_seconds signature_check_seconds stats_seconds', 'timing')
    timing = {k: number(v, .001, 60, k) for k, v in t.items()}
    notes = d['notes']; keys(notes, 'scope source commands evidence limitations', 'notes')
    for k in ('scope', 'source', 'evidence', 'limitations'):
        require(isinstance(notes[k], str), f'notes.{k}: expected text')
    require(isinstance(notes['commands'], list) and all(isinstance(v, str) for v in notes['commands']),
            'notes.commands: expected text list')
    empty = MappingProxyType({})
    memory = MappingProxyType({'cab': CAB, 'monitor': MON})
    return Protocol(path, d['id'], title, identity, ENGINE, 2, CAB_SIGNATURES + MON_SIGNATURES,
                    memory, empty, empty, MappingProxyType(timing),
                    MappingProxyType(dict(notes, commands=tuple(notes['commands']))))


class T5SessionUncertain(RuntimeError):
    """A gate word could not be confirmed restored; restart both VMs."""


class T5Unsupported(RuntimeError):
    """The pair can never produce a Live feed (for example an export cab)."""


def classify(p):
    """Return 'cab' or 'monitor' from the code itself, never from the serial alone."""
    ident, status = p.info()
    if ident[0] != SERIAL or status != 0:
        raise RuntimeError(f'not a running NM00026 VM: {ident} status {status}')
    found = []
    for role, sigs in (('cab', CAB_SIGNATURES), ('monitor', MON_SIGNATURES)):
        got = p.call(b''.join(P(a) for a, _ in sigs))
        if got == struct.pack('<%dI' % len(sigs), *(w for _, w in sigs)):
            found.append(role)
    if len(found) != 1:
        raise RuntimeError('unsupported NM00026 build (qualified: cab TED1 Ver.B1, monitor TEDL Ver.B1); '
                           'or the game has not finished loading')
    return found[0]


def fingerprint(p):
    """Read-only role check for the hub: 'cab', 'cab-export', 'monitor' or None.

    Reads only: the twelve signature words and, for a cab, the region word.
    """
    words = p.words(tuple(a for a, _ in CAB_SIGNATURES + MON_SIGNATURES))
    cab = tuple(words[:len(CAB_SIGNATURES)]) == tuple(w for _, w in CAB_SIGNATURES)
    mon = tuple(words[len(CAB_SIGNATURES):]) == tuple(w for _, w in MON_SIGNATURES)
    if cab == mon:
        return None
    if mon:
        return 'monitor'
    return 'cab-export' if p.read(CAB_REGION) & 0x7F else 'cab'


def hub_hint(p):
    role = fingerprint(p)
    if role == 'cab':
        return ('Tekken 5 DR cab (TED1 Ver.B1) recognised; Live Monitor feed with: '
                'pine_link.py --t5dr-live CAB MONITOR (or --t5dr-live with no endpoints to scan slots)')
    if role == 'monitor':
        return ('Tekken 5 DR Live Monitor (TEDL Ver.B1) recognised; feed it from a TED1 cab with: '
                'pine_link.py --t5dr-live CAB MONITOR')
    if role == 'cab-export':
        return ('Tekken 5 DR export cab (TED2, EXP region) recognised; it never sends a Live Monitor '
                'feed (Japan-only by design), so there is nothing to link')
    return None


class GateLedger:
    """Gate words this tool set to 1, kept across relay restarts and reconnects.

    A word stays here until it is confirmed back at 0. Reading 0 after a
    reconnect means the guest rebooted (or cleared it), so nothing is owed.
    """

    def __init__(self):
        self.owed = {}   # (endpoint key, address) -> client

    def owns(self, p, a):
        return (endpoint_key(p.endpoint), a) in self.owed

    def add(self, p, a):
        self.owed[(endpoint_key(p.endpoint), a)] = p

    def restore(self):
        problems = []
        for key, p in list(self.owed.items()):
            a = key[1]
            try:
                v = p.read(a)
                if v == 1:
                    p.write_words([(a, 0)])
                    v = p.read(a)
                if v == 0:
                    del self.owed[key]
                else:
                    problems.append(f'{p.endpoint} {a:#x} reads {v:#x}')
            except (OSError, EOFError, RuntimeError, ValueError, struct.error) as exc:
                problems.append(f'{p.endpoint} {a:#x}: {exc}')
        return problems


class ReadRetry:
    """Retry idempotent reads after a dropped PINE connection.

    Windows' loopback PINE connections time out after two seconds; an
    emulator stalled by window moves or shader work can miss that. Reads
    are retried on a fresh connection; writes are never replayed.
    """
    READ_OPS = frozenset({0, 1, 2, 3, 0x0C, 0x0D, 0x0E, 0x0F})

    def __init__(self, client, attempts=3, pause=.25, sleep=time.sleep):
        self.client, self.attempts, self.pause, self.sleep = client, attempts, pause, sleep

    @property
    def endpoint(self):
        return self.client.endpoint

    def _retry(self, fn, *args):
        for n in range(self.attempts):
            try:
                return fn(*args)
            except (OSError, EOFError):
                if n == self.attempts - 1:
                    raise
                self.sleep(self.pause)

    def read(self, a):
        return self._retry(self.client.read, a)

    def words(self, addrs):
        return self._retry(self.client.words, addrs)

    def block(self, a, n):
        return self._retry(self.client.block, a, n)

    def info(self):
        return self._retry(self.client.info)

    def call(self, data):
        if _read_only(data):
            return self._retry(self.client.call, data)
        return self.client.call(data)

    def write_words(self, entries):
        return self.client.write_words(entries)

    def close(self):
        self.client.close()


def _read_only(data):
    i = 0
    while i < len(data):
        op = data[i]
        if op in (0, 1, 2, 3):
            i += 5
        elif op in (0x0C, 0x0D, 0x0E, 0x0F):
            i += 1
        else:
            return False
    return True


class T5LiveRelay:
    def __init__(self, protocol=None, ledger=None):
        self.t = dict(protocol.timing) if protocol else dict(
            idle_poll_seconds=.005, signature_check_seconds=1, stats_seconds=10)
        self.ledger = ledger if ledger is not None else GateLedger()
        self.gates = []        # (client, address) open for this run
        self.session = False
        self.stats = dict(sessions=0, closed_by_monitor=0, closed_by_cab=0, batches=0, bytes=0,
                          records=0, ring_full=0, refused_busy=0, max_lag_frames=0)
        self.current = None    # the cab that owns the monitor's one session
        self.served = {}       # endpoint key -> sequence number of its last session
        self.refusing = set()  # cabs already counted as refused for this wait
        c, m = CAB['client'], MON['server']
        self.c = {k: c + v for k, v in CLIENT.items() if k not in ('batch_stride', 'batches')}
        self.cm = {k: CAB['manager'] + v for k, v in CAB_MANAGER.items()}
        self.s = {k: m + v for k, v in SERVER.items()}
        self.mm = {k: MON['manager'] + v for k, v in MON_MANAGER.items()
                   if k not in ('keybuf_bytes',)}

    # ---- roles and gates ---------------------------------------------------
    def order(self, a, b):
        if endpoint_key(a.endpoint) == endpoint_key(b.endpoint):
            raise RuntimeError('Duplicate T5DR endpoints')
        roles = {classify(a): a, classify(b): b}
        if set(roles) != {'cab', 'monitor'}:
            raise RuntimeError('T5DR live relay needs one cab (TED1) and one Live Monitor (TEDL)')
        region = roles['cab'].read(CAB_REGION)
        if region & 0x7F:
            raise T5Unsupported(f'cab region word is {region:#x} (export build such as TED2/EXP1); '
                                'the game only feeds a Live Monitor from a Japanese (TED1) cab')
        return roles['cab'], roles['monitor']

    def guard(self, p, sigs):
        got = p.call(b''.join(P(a) for a, _ in sigs))
        if got != struct.pack('<%dI' % len(sigs), *(w for _, w in sigs)):
            raise RuntimeError('T5DR instruction signature mismatch (guest reset or other build?)')

    def open_gate(self, p, a):
        """Set a gate word to 1. Returns 'foreign' when it was already 1 and not
        set by this process (an earlier run that was killed): it is used as found
        and left at 1 on exit, because this run cannot know who owns it."""
        v = p.read(a)
        if v == 1:
            if self.ledger.owns(p, a):
                self.ledger.add(p, a)       # ours, from before a reconnect: use the live client
                self.gates.append((p, a))
                return 'ours'
            return 'foreign'
        if v != 0:
            raise RuntimeError(f'T5DR subnet word {a:#x} holds {v:#x}, expected 0')
        self.ledger.add(p, a)
        self.gates.append((p, a))
        p.write_words([(a, 1)])
        if p.read(a) != 1:
            raise T5SessionUncertain('T5DR subnet word readback failed')

    def gates_intact(self):
        """False once a gate we opened reads 0 again: the emulator restarted."""
        for p, a in self.gates:
            if p.read(a) != 1:
                return False
        return True

    def close_gates(self, final=True):
        """Restore owed gates. With final=False an unreachable VM stays owed
        in the ledger (a later reconnect restores it) instead of failing."""
        self.gates = []
        problems = self.ledger.restore()
        if problems and final:
            raise T5SessionUncertain('; '.join(problems) + '; restart both VMs before reattaching')
        return problems

    # ---- what the callbacks do -------------------------------------------------
    def batch(self, b):
        st = CLIENT['batch_stride'] * b
        return {k: self.c[k] + st for k in ('batch_busy', 'batch_count', 'batch_len', 'batch_data')}

    def monitor_accept(self, mon):
        """Accept callback 0x1da600, connected path, including 0x1d8b50."""
        mm, s = self.mm, self.s
        wpos, rpos, _, _, queued = mon.words(tuple(self.s['ring'] + i for i in range(0, 0x14, 4)))
        if queued == 0:
            mon.write_words([(s['ring'], RING_START), (s['ring'] + 4, RING_START)])
        mon.write_words([(mm['keybuf_reset_words'] + i, 0) for i in range(0, 0x1C, 4)])
        base, n = mm['keybuf'], MON_MANAGER['keybuf_bytes']
        for off in range(0, n, 0x400):
            mon.write_words([(base + off + i, 0) for i in range(0, 0x400, 4)])
        accepts = mon.read(mm['accepts'])
        mon.write_words([(mm['keybuf_flag'], 0), (mm['accepts'], (accepts + 1) & 0xFFFFFFFF),
                         (s['handle'], 1), (s['connected'], 1)])

    def monitor_disconnect(self, mon):
        """Disconnect callback 0x1da818."""
        if mon.read(self.s['connected']):
            mon.write_words([(self.s['connected'], 0), (self.s['handle'], 0)])

    def cab_close(self, cab):
        """What an unanswered/closed connection leaves: connected word 0, client idle."""
        if cab.read(self.c['connected']) == 1:
            cab.write_words([(self.c['connected'], 0)])
            if cab.read(self.c['state']) == CLIENT_CONNECTED:
                cab.write_words([(self.c['state'], CLIENT_IDLE)])
            return True
        return False

    def deliver(self, mon, data):
        """Receive callback 0x1da6b0: append to the ring, then add to the queued count."""
        ring = self.s['ring']
        wpos, rpos, start, end, queued = mon.words(tuple(ring + i for i in range(0, 0x14, 4)))
        if (start, end) != (RING_START, RING_END) or not RING_START <= wpos <= RING_END:
            raise RuntimeError(f'T5DR monitor ring unsafe: {[hex(x) for x in (wpos, rpos, start, end)]}')
        n = len(data)
        if queued + n > (RING_END - RING_START) - 0x1000:
            self.stats['ring_full'] += 1
            return False
        pad = data + b'\0' * (-n % 4)
        first = min(n, RING_END - wpos)
        parts = [(self.s['ring_data'] + wpos, pad[:(first + 3) & ~3])]
        if first < n:
            # The parser continues at the ring start once it passes the end mark.
            rest = data[first:]
            parts.append((self.s['ring_data'] + RING_START, rest + b'\0' * (-len(rest) % 4)))
            nw = RING_START + len(rest)
        else:
            nw = wpos + n
        if nw >= RING_END:
            nw = RING_START
        for a, blob in parts:
            for off in range(0, len(blob), WRITE_CHUNK):
                chunk = blob[off:off + WRITE_CHUNK]
                mon.write_words([(a + off + i, struct.unpack_from('<I', chunk, i)[0])
                                 for i in range(0, len(chunk), 4)])
        mon.write_words([(ring, nw)])
        q = mon.read(ring + 0x10)   # the parser lowers this word on the main thread
        mon.write_words([(ring + 0x10, (q + n) & 0xFFFFFFFF), (self.mm['watchdog'], 0)])
        return True

    # ---- several cabs, one monitor ---------------------------------------------
    def order_many(self, clients, emit=print):
        """Return (cabs, monitor) from any number of endpoints.

        Exactly one Live Monitor is needed. Export cabs (TED2) are skipped with a
        note, because they never send a feed; with only export cabs it is an error.
        """
        keys = [endpoint_key(c.endpoint) for c in clients]
        if len(set(keys)) != len(keys):
            raise RuntimeError('Duplicate T5DR endpoints')
        cabs, mons = [], []
        for c in clients:
            (cabs if classify(c) == 'cab' else mons).append(c)
        if len(mons) != 1 or not cabs:
            raise RuntimeError('T5DR live relay needs one Live Monitor (TEDL) and at least one cab (TED1)')
        ok = []
        for c in cabs:
            region = c.read(CAB_REGION)
            if region & 0x7F:
                emit(f'T5DR: {c.endpoint} is an export cab (region word {region:#x}); it never sends a '
                     'Live feed and is left alone', flush=True)
            else:
                ok.append(c)
        if not ok:
            raise T5Unsupported('every cab is an export build (TED2/EXP1); the game only feeds a Live '
                                'Monitor from a Japanese (TED1) cab')
        return ok, mons[0]

    @staticmethod
    def cab_waiting(cab, c, cm):
        active, state, cl, conn = cab.words((cm['active'], cm['state'], c['state'], c['connected']))
        return active == 1 and state == CAB_WAIT_CONNECT and conn == 0 and cl == CLIENT_IDLE

    def monitor_ready(self, mon):
        mode, accepting, mconn = mon.words((self.mm['mode'], self.s['accepting'], self.s['connected']))
        return mode == MON_LISTENING and accepting == 1 and mconn == 0

    def step_many(self, cabs, mon, emit=print, pick='rotate'):
        """One poll for any number of cabs and one monitor.

        The monitor serves one session at a time. A cab only asks for it for about half
        a second at the start of a match (0x1d6510 sets a 30-frame timer, 3 tries); a
        cab that finds the monitor busy simply gives up for that match, as it does when
        the real monitor answers REJECTED. This does the same: it never connects a
        second cab, and the cab's own timer ends its attempt. Cabs asking at the same
        moment are served 'first' (scan order) or 'rotate' (longest since last served).
        """
        serving = self.current
        busy = self.session or not self.monitor_ready(mon)
        if self.session:
            self.step(serving, mon, emit)
            if not self.session:
                self.current = None
        waiting = []
        for cab in cabs:
            if cab is serving:
                continue
            key = endpoint_key(cab.endpoint)
            if key in self.refusing:
                if cab.read(self.cm['active']) == 0:
                    self.refusing.discard(key)
                continue
            if self.cab_waiting(cab, self.c, self.cm):
                if busy:
                    self.refusing.add(key)
                    self.stats['refused_busy'] += 1
                    emit(f'T5DR: monitor busy; {cab.endpoint} is turned away for this match', flush=True)
                else:
                    waiting.append(cab)
        if not waiting:
            return
        if pick == 'rotate':
            waiting.sort(key=lambda cab: self.served.get(endpoint_key(cab.endpoint), 0))
        chosen = waiting[0]
        self.current = chosen
        self.step(chosen, mon, emit)
        if self.session:
            self.served[endpoint_key(chosen.endpoint)] = self.stats['sessions']
            self.refusing.update(endpoint_key(c.endpoint) for c in waiting if c is not chosen)
            self.stats['refused_busy'] += len(waiting) - 1
            for c in waiting:
                if c is not chosen:
                    emit(f'T5DR: monitor busy; {c.endpoint} is turned away for this match', flush=True)
        else:
            self.current = None

    def monitor_lag(self, mon):
        """Frames the monitor's playback trails the data it holds (key frames received - played)."""
        played, got = mon.words((self.mm['play_frame'], self.mm['recv_frames']))
        return (got - played) if got >= played else 0

    # ---- one poll --------------------------------------------------------------
    def step(self, cab, mon, emit=print):
        active, state = cab.words((self.cm['active'], self.cm['state']))
        cl, conn = cab.words((self.c['state'], self.c['connected']))
        mode, accepting, mconn = mon.words((self.mm['mode'], self.s['accepting'], self.s['connected']))
        if (not self.session and active == 1 and state == CAB_WAIT_CONNECT and conn == 0
                and cl == CLIENT_IDLE and mode == MON_LISTENING and accepting == 1 and mconn == 0):
            self.monitor_accept(mon)
            cab.write_words([(self.c['connected'], 1)])   # connect-result callback 0x1d77a0
            self.session = True
            self.stats['sessions'] += 1
            emit('T5DR: live session', self.stats['sessions'], 'opened', flush=True)
            return
        if not self.session:
            return
        if active == 0 or state == 0 or conn == 0:
            if cab.read(self.c['state']) == CLIENT_CONNECTED:
                cab.write_words([(self.c['state'], CLIENT_IDLE)])
            self.monitor_disconnect(mon)
            self.session = False
            self.stats['closed_by_cab'] += 1
            emit('T5DR: live session closed by the cab', flush=True)
            return
        if not mconn:
            self.cab_close(cab)   # disconnect callback 0x1d7870: the manager resets itself
            self.session = False
            self.stats['closed_by_monitor'] += 1
            emit('T5DR: live session closed by the monitor', flush=True)
            return
        if cl == CLIENT_IDLE:
            cab.write_words([(self.c['state'], CLIENT_CONNECTED)])
        for _ in range(CLIENT['batches']):
            b = cab.read(self.c['batch_done'])
            if b >= CLIENT['batches']:
                raise RuntimeError(f'T5DR batch index unsafe: {b}')
            k = self.batch(b)
            busy, count, length = cab.words((k['batch_busy'], k['batch_count'], k['batch_len']))
            if not busy:
                break
            if not 0 < length <= CLIENT['batch_stride'] - 0x18:
                raise RuntimeError(f'T5DR batch length unsafe: {length:#x}')
            data = cab.block(k['batch_data'], (length + 3) & ~3)[:length]
            if not self.deliver(mon, data):
                break
            # send-complete callback 0x1d77f8, then the monitor's 32-byte reply
            # reaches the cab's receive callback 0x1d7850 (watchdog only).
            cab.write_words([(k['batch_busy'], 0), (k['batch_len'], 0), (k['batch_count'], 0),
                             (self.c['batch_done'], (b + 1) % CLIENT['batches']),
                             (self.cm['watchdog'], 0)])
            self.stats['batches'] += 1
            self.stats['bytes'] += length
            self.stats['records'] += count

    def run(self, a, b, shutdown, deadline, emit=print, final=True):
        return self.run_many([a, b], shutdown, deadline, emit, final)

    def run_many(self, clients, shutdown, deadline, emit=print, final=True, pick='rotate'):
        if len(clients) == 2:
            cab, mon = self.order(*clients)     # keeps the two-VM refusals and wording
            cabs = [cab]
        else:
            cabs, mon = self.order_many(clients, emit)
        emit('T5DR: cabs = ' + ', '.join(str(c.endpoint) for c in cabs) +
             f'  Live Monitor = {mon.endpoint}', flush=True)
        try:
            for p, a in [(c, CAB['subnet_flag']) for c in cabs] + [(mon, MON['subnet_flag'])]:
                if self.open_gate(p, a) == 'foreign':
                    emit(f'T5DR: gate {a:#x} on {p.endpoint} was already open (an earlier run that '
                         'was killed?); using it and leaving it as found. Restart that VM to clear it.',
                         flush=True)
            for cab in cabs:
                if self.cab_close(cab):
                    emit('T5DR: closed a connection left from an earlier run', flush=True)
            self.monitor_disconnect(mon)
            emit('ACTIVE: Tekken 5 DR experimental Live Monitor relay'
                 + (f' ({len(cabs)} cabs, pick={pick})' if len(cabs) > 1 else ''), flush=True)
            next_check = next_stats = next_lag = 0
            while not shutdown.is_set() and time.monotonic() < deadline:
                now = time.monotonic()
                if now >= next_check:
                    for cab in cabs:
                        self.guard(cab, CAB_SIGNATURES)
                    self.guard(mon, MON_SIGNATURES)
                    if not self.gates_intact():
                        raise RuntimeError('T5DR gate word reset (emulator restarted?)')
                    next_check = now + self.t['signature_check_seconds']
                if now >= next_stats:
                    emit('T5DR STATS', self.stats, flush=True)
                    next_stats = now + self.t['stats_seconds']
                if len(cabs) == 1:
                    self.step(cabs[0], mon, emit)
                else:
                    self.step_many(cabs, mon, emit, pick)
                if self.session and now >= next_lag:
                    lag = self.monitor_lag(mon)
                    self.stats['max_lag_frames'] = max(self.stats['max_lag_frames'], lag)
                    next_lag = now + 1
                shutdown.wait(self.t['idle_poll_seconds'])
        finally:
            errors = (OSError, EOFError, RuntimeError, ValueError, struct.error)
            if self.session:
                self.session = False
                try:
                    self.monitor_disconnect(mon)
                except errors as exc:
                    emit('T5DR: monitor close incomplete:', exc, flush=True)
            closed = False
            for cab in cabs:
                try:
                    closed = self.cab_close(cab) or closed
                except errors as exc:
                    emit('T5DR: cab close incomplete:', exc, flush=True)
            if closed:
                time.sleep(.3)   # let the cab manager reset while its gate is still open
            try:
                left = self.close_gates(final)
                if left:
                    emit('T5DR: gate restore pending until the VM is reachable:', '; '.join(left), flush=True)
            finally:
                emit('T5DR SESSION', self.stats, flush=True)


def default_slots(platform=None):
    """PCSX2x6's default PINE slots 28011..28018 as this platform names them."""
    import os
    import sys
    platform = platform or sys.platform
    ports = [str(28011 + i) for i in range(8)]
    if platform.startswith('win'):
        return ports
    run = os.environ.get('XDG_RUNTIME_DIR') or '/tmp'
    return [os.path.join(run, 'pcsx2.sock' if p == '28011' else f'pcsx2.sock.{p}') for p in ports]


def _scan_roles(slots, client_factory, resolve, emit):
    if resolve is None:
        from platforms import get_backend
        resolve = get_backend().resolve_endpoint
    roles = {'cab': [], 'monitor': [], 'cab-export': []}
    for slot in slots:
        try:
            target = resolve(slot)
        except (OSError, ValueError, RuntimeError):
            target = None
        if target is None:
            continue
        c = client_factory(target.address)
        keep = False
        try:
            ident, status = c.info()
            if ident[0] == SERIAL and status == 0:
                role = fingerprint(c)
                if role:
                    roles[role].append(c)
                    keep = True
        except (OSError, EOFError, RuntimeError, ValueError, struct.error):
            pass
        finally:
            if not keep:
                c.close()
    for c in roles['cab-export']:
        emit('T5DR: export cab (TED2) on', c.endpoint, 'never sends a Live feed; ignored', flush=True)
        c.close()
    return roles


def find_pair(slots, client_factory, resolve=None, emit=print):
    """Scan slots read-only for exactly one TED1 cab and one TEDL monitor.

    Empty slots are skipped without connecting where the backend can tell
    (Windows listener table, missing Unix sockets). Non-T5DR slots are
    closed again at once so the scan never holds another game's PINE slot.
    """
    roles = _scan_roles(slots, client_factory, resolve, emit)
    if len(roles['cab']) == 1 and len(roles['monitor']) == 1:
        return roles['cab'][0], roles['monitor'][0]
    if len(roles['cab']) > 1 or len(roles['monitor']) > 1:
        emit('T5DR: more than one cab or monitor found; name the two endpoints explicitly', flush=True)
    for c in roles['cab'] + roles['monitor']:
        c.close()
    return None


def find_set(slots, client_factory, resolve=None, emit=print):
    """Like find_pair, but any number of TED1 cabs (at least one) with exactly one monitor.

    Returns the clients in slot order (cabs first, then the monitor), or None.
    """
    roles = _scan_roles(slots, client_factory, resolve, emit)
    if roles['cab'] and len(roles['monitor']) == 1:
        return roles['cab'] + roles['monitor']
    if len(roles['monitor']) > 1:
        emit('T5DR: more than one Live Monitor found; name the endpoints explicitly', flush=True)
    for c in roles['cab'] + roles['monitor']:
        c.close()
    return None


def cli(argv, client_factory):
    """pine_link.py --t5dr-live [ENDPOINT ENDPOINT ...] [--slots S,S,...] [--pick first|rotate]
    [--seconds N] [--protocol-dir DIR]

    With two or more endpoints (any order) those VMs are used: one TEDL Live
    Monitor and one or more TED1 cabs. With none, the default PINE slots (or
    --slots) are scanned read-only until at least one TED1 cab and one TEDL
    Live Monitor are running. The monitor shows one cab at a time (first come,
    first served); --pick says which of several cabs that ask at the same
    moment gets it: 'rotate' (default, the one served longest ago) or 'first'.
    """
    import argparse
    import signal
    import threading
    from pathlib import Path
    from protocol_registry import scan
    from pine_config import DEFAULT_PROTOCOLS
    parser = argparse.ArgumentParser(prog='pine_link.py --t5dr-live', description=cli.__doc__)
    parser.add_argument('endpoints', nargs='*')
    parser.add_argument('--slots', default=None, help='comma-separated PINE slots to scan')
    parser.add_argument('--seconds', type=float, default=None)
    parser.add_argument('--pick', choices=('first', 'rotate'), default='rotate')
    parser.add_argument('--protocol-dir', default=DEFAULT_PROTOCOLS)
    args = parser.parse_args(argv)
    if len(args.endpoints) == 1:
        parser.error('give two or more endpoints (cabs and one monitor, any order) or none to scan slots')
    registry = scan(Path(args.protocol_dir))
    protocol = next((p for p in registry.entries.values() if p.engine == ENGINE), None)
    if protocol is None:
        print('T5DR PROFILE MISSING OR REJECTED:', *registry.issues, flush=True)
        return 2
    shutdown = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: shutdown.set())
    deadline = time.monotonic() + args.seconds if args.seconds is not None else float('inf')
    make = lambda e: ReadRetry(client_factory(e))
    slots = [s.strip() for s in args.slots.split(',') if s.strip()] if args.slots else default_slots()
    clients = [make(e) for e in args.endpoints]
    ledger = GateLedger()
    status = 0
    last_wait = None
    try:
        while not shutdown.is_set() and time.monotonic() < deadline:
            if not args.endpoints and not clients:
                found = find_set(slots, make)
                if found is None:
                    if last_wait != 'scan':
                        print('T5DR WAITING: scanning', len(slots), 'slots for TED1 cabs and a TEDL monitor',
                              flush=True)
                        last_wait = 'scan'
                    shutdown.wait(2)
                    continue
                clients = list(found)
            relay = T5LiveRelay(protocol, ledger)
            try:
                relay.run_many(clients, shutdown, deadline, final=False, pick=args.pick)
                last_wait = None
            except T5SessionUncertain as exc:
                print('T5DR SESSION UNCONFIRMED:', exc, flush=True)
                status = 1
                break
            except T5Unsupported as exc:
                print('T5DR UNSUPPORTED:', exc, flush=True)
                if args.endpoints:
                    status = 2
                    break
            except (OSError, EOFError, RuntimeError, ValueError, struct.error) as exc:
                if str(exc) != last_wait:
                    print('T5DR WAITING:', exc, flush=True)
                    last_wait = str(exc)
            if not args.endpoints:
                for c in clients:
                    c.close()
                clients = []   # rescan: an emulator may have moved slot after a restart
            shutdown.wait(2)
    finally:
        left = ledger.restore()
        for c in clients:
            c.close()
        if left:
            print('T5DR SESSION UNCONFIRMED:', '; '.join(left), '; restart those VMs before reattaching',
                  flush=True)
            status = 1
    print('PiNE.LINK T5DR stopped', flush=True)
    return status
