"""Offline Cobra native socket feasibility checks; no VM or network access.

The pair model transports opaque synthetic datagrams only. Metadata lives in
Python objects, not guest memory. No native installation or timeout clock ABI
is implied by these tests.
"""
from collections import deque
from dataclasses import dataclass
from tools.audit_cobra_native_socket import OriginalElf, HASHES, envelope, require


@dataclass(frozen=True)
class Revision:
    name: str
    digest: str
    configuration_bind: int
    configuration_call: int
    socket_bind: int
    timeout_branch: int
    timeout_counter: int
    reset: int


EX = Revision('EX', HASHES[1], 0x25b294, 0x25c6c4, 0x25ac84,
              0x25dd3c, 0xc751e4, 0x25dd2c)
JP = Revision('JP', HASHES[2], 0x25b414, 0x25c844, 0x25ae04,
              0x25debc, 0xc753e4, 0x25deac)


def audit_configuration(elf, rev):
    """Confirm distinct native service IDs and config transfer sizes."""
    require(elf.words(rev.configuration_bind, 3)[::2] == (0x3c058000, 0x34a51101), 'configuration service changed')
    require(elf.words(rev.socket_bind, 3)[::2] == (0x3c058000, 0x34a51201), 'socket service changed')
    require(elf.words(rev.configuration_call, 4)[0] == 0x24081000 and
            elf.words(rev.configuration_call, 4)[3] == 0x240a1000, 'configuration envelope changed')
    return {'configuration_service': '0x80001101', 'socket_service': '0x80001201',
            'configuration_request': 4096, 'configuration_reply': 4096}


def timeout_replay(elf, rev, result, count):
    """Replay only the native timeout-counter branch on one synthetic word.

    Not the receiver thread, a guest-memory API or evidence of timeout units.
    """
    require(type(count) is int and 0 <= count <= 10, 'counter range')
    require(type(result) is int and -(1 << 31) <= result < (1 << 31), 'result range')
    start = rev.timeout_branch
    end = start + 0x40
    words = elf.words(start, 16)
    r = [0] * 32
    r[16] = result & 0xffffffff
    mem = {rev.timeout_counter: count}
    pc = start

    def signed(n):
        return n - 0x100000000 if n & 0x80000000 else n

    def linear(w):
        op, rs, rt = w >> 26, (w >> 21) & 31, (w >> 16) & 31
        imm = w & 0xffff
        simm = imm if imm < 0x8000 else imm - 0x10000
        if w == 0:
            return
        if op == 15:
            r[rt] = imm << 16
        elif op == 9:
            r[rt] = (r[rs] + simm) & 0xffffffff
        elif op == 10:
            r[rt] = int(signed(r[rs]) < simm)
        elif op in (35, 43):
            addr = (r[rs] + simm) & 0xffffffff
            require(addr in mem, 'unallocated synthetic counter')
            if op == 35:
                r[rt] = mem[addr]
            else:
                mem[addr] = r[rt]
        else:
            raise ValueError('unexpected instruction in fixed timeout window')
        r[0] = 0

    for _ in range(32):
        if pc == end:
            return mem[rev.timeout_counter]
        require(start <= pc < end and pc % 4 == 0, 'timeout window escape')
        w = words[(pc-start)//4]
        op = w >> 26
        if op == 5:
            taken = r[(w >> 21) & 31] != r[(w >> 16) & 31]
            require(words[(pc-start)//4+1] == 0, 'unexpected delay slot')
            imm = w & 0xffff
            pc = pc+4+4*(imm if imm < 0x8000 else imm-0x10000) if taken else pc+8
        else:
            linear(w)
            pc += 4
    raise ValueError('timeout replay budget exceeded')


@dataclass(frozen=True, eq=False)
class Ticket:
    role: int
    capacity: int


class OfflinePair:
    """Copy-only model of an already-open isolated pair, no socket ABI.

    Both directions have bounded FIFO queues and independently pending receives.
    Closing the experiment retires all tickets and packets. An empty receive
    is pending, not success or a guessed native timeout result.
    """
    def __init__(self, depth=60):
        require(type(depth) is int and 1 <= depth <= 60, 'queue depth')
        self.depth = depth
        self.queues = [deque(), deque()]
        self.pending = [None, None]
        self.closed = False
        self.sent = [0, 0]
        self.received = [0, 0]

    def close(self):
        self.closed = True
        self.pending[:] = [None, None]
        for q in self.queues:
            q.clear()

    def check(self, role):
        require(not self.closed and type(role) is int and role in (0, 1), 'invalid pair or role')

    def send(self, role, data):
        self.check(role)
        require(type(data) is bytes, 'immutable datagram required')
        envelope(True, len(data))
        q = self.queues[1-role]
        if len(q) >= self.depth:
            self.close()
            raise ValueError('queue overflow: pair closed')
        q.append(data)
        self.sent[role] += 1
        return len(data)

    def begin(self, role, capacity):
        self.check(role)
        envelope(False, capacity)
        require(self.pending[role] is None, 'overlapping receive')
        ticket = Ticket(role, capacity)
        self.pending[role] = ticket
        return ticket

    def poll(self, role, ticket):
        self.check(role)
        require(isinstance(ticket, Ticket) and self.pending[role] is ticket, 'stale or foreign ticket')
        q = self.queues[role]
        if not q:
            return None
        if len(q[0]) > ticket.capacity:
            self.close()
            raise ValueError('unqualified truncation: pair closed')
        self.pending[role] = None
        self.received[role] += 1
        return q.popleft()


def audit_original(path, rev):
    elf = OriginalElf(path, rev.digest)
    configuration = audit_configuration(elf, rev)
    for count in range(11):
        for result in (-500, -501, -1, 0, 1, 2047):
            got = timeout_replay(elf, rev, result, count)
            require(got == (min(count+1, 10) if result == -500 else count), 'counter behavior mismatch')
    # This separate positive-receive path explicitly clears the counter.
    require(elf.words(rev.reset, 2) == (0x3c0100c7, 0xac200000 | (rev.timeout_counter & 0xffff)), 'counter reset changed')
    return {'revision': rev.name, **configuration, 'timeout_cases': 66,
            'counter_saturates_at': 10, 'positive_receive_reset_anchor': True,
            'installation_allowed': False}
