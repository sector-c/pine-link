"""Read-only TC4LOAD socket boundary audit; never installs or writes guest RAM.

The small instruction replay is an offline proof over selected, hash-pinned
native list operations. It does not execute the game's socket or thread code,
claim atomic PINE writes, or supply a runnable guest adapter.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

ELF_SHA256 = 'eae3aed7d74462857b7fe0338beed93979a47aa6d5f4dafa4f9c4ef4096d415c'
TX_FREE, TX_FILL, TX_FLIGHT, TX_QUEUE = 0xc20fd0, 0xc20fd4, 0xc20fd8, 0xc20fdc
RX_FREE, RX_BUSY, RX_READY = 0xc20fe4, 0xc20fe8, 0xc20fec
FLAGS, SOCKET, SEMA = 0xc20fa0, 0xc20f10, 0xc1fb44
PREV, NEXT = 0x440, 0x444
HEADS = (TX_FREE, TX_FILL, TX_FLIGHT, TX_QUEUE, RX_FREE, RX_BUSY, RX_READY)

# Instruction anchors independently checked against the original TC4LOAD.
ANCHORS = {
    'signal_semaphore_syscall': (0x10d580, 0x24030042),
    'wait_semaphore_syscall': (0x10d5a0, 0x24030044),
    'tx_open_bit_test': (0x3649d0, 0x32030020),
    'tx_open_bit_branch': (0x3649d4, 0x10600126),
    'tx_pool_lock': (0x3649e0, 0x0c043568),
    'tx_pool_lock_arg': (0x3649e4, 0x8c44fb44),
    'tx_detach': (0x364ba4, 0xac450fd8),
    'tx_queue_advance': (0x364bb0, 0xac640fdc),
    'tx_unlock_before_io': (0x364d1c, 0x0c043560),
    'sendto': (0x364d60, 0x0c0b6442),
    'tx_lock_after_io': (0x364d70, 0x0c043568),
    'tx_lock_after_io_arg': (0x364d74, 0x8c44fb44),
    'tx_result_size_test': (0x364d8c, 0x12030018),
    'tx_recycle': (0x364e4c, 0xac430fd0),
    'tx_clear_flight': (0x364e54, 0xac400fd8),
    'rx_open_bit_test': (0x362300, 0x32220020),
    'rx_open_bit_branch': (0x362304, 0x1040ff9c),
    'rx_pool_lock': (0x362310, 0x0c043568),
    'rx_pool_lock_arg': (0x362314, 0x8c44fb44),
    'rx_detach': (0x362354, 0xac450fe8),
    'rx_free_advance': (0x362364, 0xac640fe4),
    'rx_unlock_before_io': (0x362384, 0x0c043560),
    'recvfrom': (0x3623cc, 0x0c0b63d2),
    'rx_lock_after_io': (0x36242c, 0x0c043568),
    'rx_lock_after_io_arg': (0x362430, 0x8c44fb44),
    'rx_native_ping_reset': (0x362624, 0xac400fb4),
    'rx_ready_publish': (0x3626d4, 0xac450fec),
    'rx_clear_busy': (0x362720, 0xac400fe8),
    'rx_consumer_lock': (0x36386c, 0x0c043568),
    'rx_consumer_lock_arg': (0x363870, 0x8c44fb44),
    'rx_consumer_recycle': (0x3638bc, 0xac640fe4),
    'rx_consumer_unlock': (0x3638d8, 0x0c043560),
    'socket_create': (0x364fc4, 0x0c0b6360),
    'socket_open': (0x364fec, 0x0c0b637c),
    'socket_id_publish': (0x36504c, 0xac500f10),
    'socket_flags_publish': (0x365050, 0xac850fa0),
    'rx_libnet_bind': (0x362150, 0x0c0b65e6),
    'tx_libnet_bind': (0x364398, 0x0c0b65e6),
    'peer_address_resolve': (0x364fa0, 0x0c0b62d8),
}

# Exact basic-block windows: halt before subsequent calls and code paths.
# No arbitrary entry point or live execution is supported.
WINDOWS = {
    'tx_detach': (0x364b9c, 0x364bc8, (0x364bc8,)),
    'tx_recycle': (0x364e18, 0x364e58, (0x364e58,)),
    'rx_detach': (0x362350, 0x362380, (0x362380,)),
    'rx_publish': (0x3626a8, 0x362724, (0x362728, 0x362b88)),
    'rx_recycle': (0x363874, 0x3638c0, (0x3638c0, 0x3638d4)),
}


def word(elf, address):
    return struct.unpack_from('<I', elf, address - 0x100000 + 0x100)[0]


def inspect_elf(path):
    elf = Path(path).read_bytes()
    if hashlib.sha256(elf).hexdigest() != ELF_SHA256:
        raise ValueError('not the qualified TC4LOAD ELF')
    for name, (addr, expected) in ANCHORS.items():
        if word(elf, addr) != expected:
            raise ValueError('instruction mismatch: ' + name)
    return elf


def signed16(n):
    return n if n < 0x8000 else n - 0x10000


class Replay:
    """Tiny bounded MIPS subset for the five fixed native list snippets.

    Memory is synthetic, word-aligned and explicitly allocated. Unknown
    instructions, unallocated accesses and control-flow escapes fail closed.
    Branch delay slots (including branch-likely annulment) are modeled.
    """
    def __init__(self, elf, mem):
        self.elf = elf
        self.mem = mem
        self.r = [0] * 32
        self.steps = 0

    def linear(self, pc):
        w = word(self.elf, pc)
        if w == 0:
            return
        op, rs, rt = w >> 26, (w >> 21) & 31, (w >> 16) & 31
        imm = w & 0xffff
        if op == 15:
            self.r[rt] = imm << 16
        elif op in (35, 43):
            addr = (self.r[rs] + signed16(imm)) & 0xffffffff
            if addr & 3 or addr not in self.mem:
                raise ValueError('unallocated replay memory access')
            if op == 35:
                self.r[rt] = self.mem[addr]
            else:
                self.mem[addr] = self.r[rt]
        elif op == 12:
            self.r[rt] = self.r[rs] & imm
        elif op == 0 and w & 63 == 0x2d:  # daddu / move
            self.r[(w >> 11) & 31] = (self.r[rs] + self.r[rt]) & 0xffffffff
        else:
            raise ValueError(f'unsupported replay instruction {w:08x} at {pc:08x}')
        self.r[0] = 0

    def run(self, name, registers=None):
        start, end, exits = WINDOWS[name]
        self.r = [0] * 32
        for reg, value in (registers or {}).items():
            self.r[reg] = value
        pc = start
        self.steps = 0
        while pc not in exits:
            if not start <= pc < end or self.steps >= 1000:
                raise ValueError('replay exceeded fixed boundary')
            self.steps += 1
            w = word(self.elf, pc)
            op, rs, rt = w >> 26, (w >> 21) & 31, (w >> 16) & 31
            if op in (4, 5, 20, 21):
                equal = self.r[rs] == self.r[rt]
                take = equal if op in (4, 20) else not equal
                if take or op in (4, 5):
                    self.linear(pc + 4)
                pc = pc + 4 + 4 * signed16(w & 0xffff) if take else pc + 8
            else:
                self.linear(pc)
                pc += 4
        return pc


def set_list(mem, head, nodes):
    mem[head] = nodes[0] if nodes else 0
    for i, n in enumerate(nodes):
        mem[n + PREV] = nodes[i - 1] if i else 0
        mem[n + NEXT] = nodes[i + 1] if i + 1 < len(nodes) else 0


def chain(mem, head):
    nodes, node = [], mem[head]
    while node:
        if node in nodes or len(nodes) >= 60 or mem[node + PREV] != (nodes[-1] if nodes else 0):
            raise ValueError('invalid replay list')
        nodes.append(node)
        node = mem[node + NEXT]
    return tuple(nodes)


def audit_pool(mem, heads, pool):
    all_nodes = [n for head in heads for n in chain(mem, head)]
    if len(all_nodes) != len(set(all_nodes)) or set(all_nodes) != set(pool):
        raise ValueError('replay pool accounting failed')


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def replay_ownership(elf, cycles=240):
    if type(cycles) is not int or not 1 <= cycles <= 10000:
        raise ValueError('bounded replay cycles required')
    tx = tuple(0x800000 + i * 0x480 for i in range(60))
    rx = tuple(0x900000 + i * 0x480 for i in range(60))
    mem = dict.fromkeys(HEADS, 0)
    mem[FLAGS] = 0x40  # model the native connected branch, not a live flag write
    for n in tx + rx:
        mem[n+PREV] = mem[n+NEXT] = 0
    set_list(mem, TX_FREE, tx)
    set_list(mem, RX_FREE, rx)
    cpu = Replay(elf, mem)
    for i in range(cycles):
        # Synthetic producer: enqueue one block. All subsequent list changes
        # in the test use the exact original TC4LOAD instruction snippets.
        free = chain(mem, TX_FREE)
        src = free[0]
        set_list(mem, TX_FREE, free[1:])
        set_list(mem, TX_QUEUE, (src,))
        cpu.run('tx_detach', {5: src})
        require(chain(mem, TX_FLIGHT) == (src,) and not mem[TX_QUEUE], "TX detach failed")
        audit_pool(mem, HEADS[:4], tx)
        # Model successful socket copy (no host list changes).
        cpu.run('tx_recycle')
        require(not mem[TX_FLIGHT] and len(chain(mem, TX_FREE)) == 60, "TX retirement failed")
        audit_pool(mem, HEADS[:4], tx)
        # Exercise both empty and nonempty RX-ready publication paths.
        count = 1 + i % 3
        for _ in range(count):
            dst = mem[RX_FREE]
            cpu.run('rx_detach', {5: dst})
            require(chain(mem, RX_BUSY) == (dst,), "RX detach failed")
            audit_pool(mem, HEADS[4:], rx)
            before = chain(mem, RX_READY)
            require(cpu.run('rx_publish', {5: dst}) == 0x362b88, 'RX publication branch refused')
            require(chain(mem, RX_READY) == before + (dst,) and not mem[RX_BUSY], "RX publish failed")
            audit_pool(mem, HEADS[4:], rx)
        for _ in range(count):
            cpu.run('rx_recycle')
            audit_pool(mem, HEADS[4:], rx)
        require(not mem[RX_READY] and len(chain(mem, RX_FREE)) == 60, "RX retirement failed")
    return {'cycles': cycles, 'native_tx_retirements': cycles,
            'native_rx_publications_and_retirements': sum(1+i%3 for i in range(cycles)),
            'final_tx_free': len(chain(mem, TX_FREE)), 'final_rx_free': len(chain(mem, RX_FREE)),
            'scope': 'offline replay of native list instructions on synthetic pools; no socket or VM execution'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('elf', help='locally extracted original TC4LOAD; not included')
    parser.add_argument('--cycles', type=int, default=240)
    args = parser.parse_args()
    elf = inspect_elf(args.elf)
    result = replay_ownership(elf, args.cycles)
    result['elf_sha256'] = ELF_SHA256
    result['verified_instruction_anchors'] = len(ANCHORS)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
