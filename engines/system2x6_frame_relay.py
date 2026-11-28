"""EX-only paused game-layer research relay. Not native UE PCB emulation.
Requires disposable VMs, independent checkpoints/restart and a caller-owned step.
Never used by automatic protocol discovery. No instruction patches.
"""
import hashlib
import struct
from engines.system2x6_observe import ArcadeObserver, ee_address

ENGINE = 'system2x6-frame-relay-experimental-v1'
TX, RX, CTX, FLAGS = 0x75b170, 0x75a970, 0x75b970, 0xc741bc


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def encode(payload):
    """Source length L-1 -> original zero-prefixed, sum8 wire candidate."""
    require(isinstance(payload, bytes) and 7 <= len(payload) <= 2045, 'source length')
    require(payload[:2] == b'U1', 'source header')
    return b'\0' + payload + bytes([(1 + sum(payload)) & 255])


def decode(wire):
    require(isinstance(wire, bytes) and 9 <= len(wire) <= 2047, 'wire length')
    require(wire[0] == 0 and wire[1:3] == b'U1', 'wire header')
    require(wire[-1] == (1 + sum(wire[1:-1])) & 255, 'wire checksum')
    # The native RX copy includes the checksum byte.
    return wire[1:]


def read(p, offset, size):
    b = p.block(ee_address(offset, size), size)
    require(len(b) == size, 'short read')
    return b


def commands(offset, data):
    ee_address(offset, len(data))
    return b''.join(struct.pack('<BII', 6, ee_address(offset+i), int.from_bytes(data[i:i+4], 'little')) for i in range(0,len(data),4))


def check_receipt(before, after, source):
    """Native 0x1d1e80..0x1d1eb0: ACK copied, expected advances on matching sequence."""
    require(len(source) >= 7 and source[:2] == b'U1', 'peer source header')
    require(after['ack'] == source[5], 'peer acknowledgement not consumed')
    expected = (before['expected'] + int(source[6] == before['expected'])) & 255
    require(after['expected'] == expected, 'peer sequence not consumed')


class FrameRelay:
    def __init__(self, clients):
        self.clients = tuple(clients)
        require(len(self.clients) == 2 and len({p.endpoint for p in self.clients}) == 2, 'two distinct endpoints required')
        self.observer = ArcadeObserver()
        self.identity = None
        self.failed = False

    def inspect(self, p, role):
        s = self.observer.sample(p)
        require(s['status'] == 1 and s['selector'] == role, 'paused native roles 0 and 1 required')
        require(s['local_port'] == s['peer_port'] == 0 and s['transport_words'][2:] == [0xffffffff]*3, 'native connection already active')
        require((s['flags'] & ~0x60) == (1 if role == 0 else 9), 'native transport state changed')
        require(s['tx_source'] == TX and s['rx_destination'] == RX and s['rx_length_field'] == 0 and s['alternate_rx_length_field'] == 0, 'buffer contract changed')
        c = read(p, CTX, 0x60)
        mode, state, command, good = struct.unpack_from('<4I', c)
        n = s['tx_length_field']
        require(mode in (2,3) and 8 <= n <= 2046, 'unsupported context/length')
        source = read(p, TX, (n+2)&~3)[:n-1]
        require(source[:2] == b'U1' and source[4] == mode, 'native source header changed')
        require(read(p, TX, (n+2)&~3)[:n-1] == source, 'unstable source')
        return dict(identity=tuple(s['identity']),mode=mode,state=state,command=command,good=good,
                    frame_counter=struct.unpack_from('<H', c, 16)[0],expected=c[0x4d],ack=c[0x4e],
                    rx_header=read(p,RX,4).hex(),flags=s['flags'],source_bytes=len(source),
                    source_sha256=hashlib.sha256(source).hexdigest()), source

    def inspect_pair(self):
        rows = [self.inspect(p,i) for i,p in enumerate(self.clients)]
        ids = [r[0]['identity'] for r in rows]
        require(ids[0] == ids[1] and (self.identity is None or ids[0] == self.identity), 'pair identity changed')
        self.identity = ids[0]
        return rows

    def exchange(self, step):
        """One publication only; a failed session must be discarded and both VMs restored."""
        require(not self.failed, 'failed relay session; restore both VMs')
        try:
            return self._exchange(step)
        except BaseException:
            self.failed = True
            raise

    def exchange_bounded(self, advance, max_steps=20):
        """advance(pending_indices) must advance only those VMs and return paused.
        Loading can take several guest frames per packet cycle. Never republish while waiting.
        """
        require(type(max_steps) is int and 1 <= max_steps <= 20, 'step budget')
        def step():
            start = [p.read(ee_address(CTX+16)) & 65535 for p in self.clients]
            for _ in range(max_steps):
                now = [p.read(ee_address(CTX+16)) & 65535 for p in self.clients]
                delta = [(n-s)&65535 for n,s in zip(now,start)]
                require(all(d <= 1 for d in delta), 'multiple packet cycles')
                require(all(self.observer.check(p)[1] == 1 for p in self.clients), 'VM not paused')
                if all(d == 1 for d in delta): return
                advance(tuple(i for i,d in enumerate(delta) if d == 0))
            now = [p.read(ee_address(CTX+16)) & 65535 for p in self.clients]
            require(all((n-s)&65535 == 1 for n,s in zip(now,start)), 'bounded packet step timeout')
            require(all(self.observer.check(p)[1] == 1 for p in self.clients), 'VM not paused')
        return self.exchange(step)

    def _exchange(self, step):
        """Both VMs paused. Caller supplies one frame advance of both VMs.
        On ANY error stop, do not retry writes; restore checkpoints or restart both.
        Data and synthetic completion bits are not rolled back by this class.
        """
        rows = self.inspect_pair(); before = [r[0] for r in rows]
        require(all(r['rx_header'][:4] == '0000' for r in before), 'unconsumed RX')
        plans = []
        for i,p in enumerate(self.clients):
            payload = decode(encode(rows[1-i][1]))
            n = (len(payload)+3)&~3
            old = read(p,RX,n)
            plans.append((payload + old[len(payload):],before[i]['flags'] | 0x60))
        for i,p in enumerate(self.clients):
            require(self.inspect(p,i)[0] == before[i], 'context changed before write')
            data,flags = plans[i]
            p.call(commands(RX,data)+commands(FLAGS,struct.pack('<I',flags)))
            require(read(p,RX,len(data)) == data and p.read(ee_address(FLAGS)) == flags, 'write readback failed')
        step()
        after = [r[0] for r in self.inspect_pair()]
        require(all(r['rx_header'][:4] == '0000' for r in after), 'peer header not consumed')
        require(all((b['frame_counter']-a['frame_counter'])&65535 == 1 for a,b in zip(before,after)), 'native packet frame counter not +1')
        for i in range(2):
            check_receipt(before[i], after[i], rows[1-i][1])
        return {'before':before,'after':after}
