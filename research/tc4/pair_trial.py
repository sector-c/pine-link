"""Deliver up to eight consecutive attract packets each way between two fresh TC4 VMs."""
import argparse
import json
from pathlib import Path
import struct
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engines.system256_tc4_fingerprint import fingerprint
from engines.system2x6_tc4 import decode_data
from pine_sol import Pine

FLAGS, OBJ = 0xc20fa0, 0x5acf60
TX_FREE, TX_QUEUE = 0xc20fd0, 0xc20fdc
RX_FREE, RX_BUSY, RX_READY = 0xc20fe4, 0xc20fe8, 0xc20fec
PREV, NEXT, SIZE = 0x440, 0x444, 0x440


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def valid_pointer(address, length):
    return address % 4 == 0 and 0x100000 <= address <= 0x2000000 - length


def inventory(p, head):
    nodes = []
    node = p.read(head)
    previous = 0
    while node:
        require(len(nodes) < 60 and node not in nodes and valid_pointer(node, NEXT + 4),
                'invalid pool address or cycle')
        back, following = p.words((node + PREV, node + NEXT))
        require(back == previous, 'inconsistent free list')
        nodes.append(node)
        previous, node = node, following
    require(len(nodes) == 60, 'expected a fresh 60-block pool')
    return set(nodes)


class Cabinet:
    def __init__(self, p):
        self.p = p
        require(fingerprint(p), 'unknown TC4LOAD')
        epoch, _ = p.connection_snapshot()
        p.pin_connection(epoch)
        self.obj = p.read(OBJ)
        require(valid_pointer(self.obj, 0x5890), 'invalid link object')
        self.role = p.read(self.obj + 0x5888)
        require(p.words((FLAGS, TX_QUEUE, RX_BUSY, RX_READY, 0xc20f10, 0x5ac8ec)) ==
                (0x410, 0, 0, 0, 0xffffffff, 1), 'cold Super256 attract state required')
        self.tx = inventory(p, TX_FREE)
        self.rx = inventory(p, RX_FREE)
        blocks = sorted(self.tx | self.rx)
        require(len(blocks) == 120 and all(b-a >= NEXT+4 for a,b in zip(blocks,blocks[1:])),
                'overlapping pools')
        self.last = None
        self.frame = None

    def guard(self):
        require(self.p.words((OBJ, FLAGS, self.obj+0x5860, self.obj+0x5864,
                              self.obj+0x5884, self.obj+0x5888, RX_BUSY, 0xc20fa4)) ==
                (self.obj, 0xc51, 0, 3, 0, self.role, 0, 0), 'transport changed')

    def peek(self):
        ptr = self.p.read(TX_QUEUE if self.last is None else self.last + NEXT)
        if not ptr:
            return None
        require(ptr in self.tx, 'TX pointer outside inventoried pool')
        data = self.p.block(ptr, SIZE)
        block = decode_data(data)
        require(block.first and block.last, 'trial requires single-block attract frames')
        require(self.frame is None or block.frame == (self.frame+1) & 0xffffffff,
                'source frame discontinuity')
        return ptr, block, data

    def publish(self, data, sequence):
        self.guard()
        head, ready = self.p.words((RX_FREE, RX_READY))
        require(head in self.rx and ready == 0, 'receiver busy')
        back, following = self.p.words((head+PREV, head+NEXT))
        require(back == 0 and following in self.rx and self.p.read(following+PREV) == head,
                'receiver pool links changed')
        packet = bytearray(data)
        kind, = struct.unpack_from('<I', packet, 4)
        struct.pack_into('<I', packet, 4, kind | 0x1000)
        struct.pack_into('<I', packet, 24, sequence)
        self.p.write_words([(head+i*4,v) for i,(v,) in enumerate(struct.iter_unpack('<I',packet))])
        require(self.p.block(head,SIZE) == packet, 'payload readback failed')
        self.guard()
        require(self.p.words((RX_FREE,RX_READY,head+NEXT,following+PREV)) ==
                (head,0,following,head), 'receiver changed before publication')
        self.p.write_words([(RX_FREE,following),(following+PREV,0),(head+NEXT,0),
                            (head+PREV,0),(RX_READY,head)])
        return head


def run(cabs, count):
    require({c.role for c in cabs} == {0,1}, 'need distinct master and slave')
    for c in cabs:
        require(c.p.read(FLAGS) == 0x410, 'flags changed before arming')
        c.p.write_words([(FLAGS,0xc51)])
    deadline = time.monotonic()+2
    while any(c.p.read(c.obj+0x5864) != 3 for c in cabs):
        require(time.monotonic()<deadline,'link state 3 timeout')
        time.sleep(.001)
    for sequence in range(1,count+1):
        pending = []
        for src,dst in (cabs,cabs[::-1]):
            src.guard()
            item = src.peek()
            while item is None:
                require(time.monotonic()<deadline,'source packet timeout')
                src.guard()
                item = src.peek()
            ptr,block,data = item
            head = dst.publish(data,sequence)
            src.last,src.frame = ptr,block.frame
            pending.append((dst,head,block))
        for dst,head,block in pending:
            while True:
                dst.guard()
                ready,free,frame,nbytes = dst.p.words((RX_READY,RX_FREE,0x5acf68,dst.obj+0x5840))
                if (ready,free,frame,nbytes) == (0,head,block.frame,len(block.payload)):
                    break
                require(time.monotonic()<deadline,'peer acceptance timeout')
            print(json.dumps(dict(receiver=dst.role,frame=frame,bytes=nbytes,sequence=sequence)),flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('endpoints',nargs=2)
    parser.add_argument('--count',type=int,choices=range(1,9),default=4)
    args = parser.parse_args()
    clients = [Pine(e) for e in args.endpoints]
    try:
        run([Cabinet(p) for p in clients],args.count)
    finally:
        for p in clients:
            p.close()
