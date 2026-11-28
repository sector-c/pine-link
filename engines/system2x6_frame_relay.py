"""Paused game-layer research relay. EX gameplay evidence; JP research only.
Not native UE PCB emulation.
Requires disposable VMs, independent checkpoints/restart and a caller-owned step.
Never used by automatic protocol discovery. No instruction patches.
"""
import hashlib
import struct
from arcade_profiles import EX, JP
from virtual_nodes import endpoint_key
from arcade_profiles import EX, JP
from virtual_nodes import endpoint_key
from engines.system2x6_observe import ArcadeObserver, ee_address
from engines.cobra_packet import require, encode, decode, check_receipt

ENGINE = 'system2x6-frame-relay-experimental-v1'
TX, RX, CTX, FLAGS = 0x75b170, 0x75a970, 0x75b970, 0xc741bc
# Whole original scheduler region, independently rehashed from both original
# executables. The existing discovery fingerprints deliberately do not cover it.
STOCK_SCHEDULERS = {
    EX.id: (0x25d870, '6f5161d8fceb524fe4efaa1df3256bc728982d0724d24233a16146321615d09a'),
    JP.id: (0x25d9f0, '6196b6c754a79536ea3cd0aa5f6d08e74f0d35784f8ee2233720e96ff5d679e2'),
}
# Whole original scheduler region, independently rehashed from both original
# executables. The existing discovery fingerprints deliberately do not cover it.
STOCK_SCHEDULERS = {
    EX.id: (0x25d870, '6f5161d8fceb524fe4efaa1df3256bc728982d0724d24233a16146321615d09a'),
    JP.id: (0x25d9f0, '6196b6c754a79536ea3cd0aa5f6d08e74f0d35784f8ee2233720e96ff5d679e2'),
}


def read(p, offset, size):
    b = p.block(ee_address(offset, size), size)
    require(len(b) == size, 'short read')
    return b


def commands(offset, data):
    ee_address(offset, len(data))
    return b''.join(struct.pack('<BII', 6, ee_address(offset+i), int.from_bytes(data[i:i+4], 'little')) for i in range(0,len(data),4))


class FrameRelay:
    def __init__(self, clients, *, profile=EX):
        # JP is a direct, explicit research opt-in. It remains unqualified in
        # arcade_discovery and must not be selected by the standard launcher.
        require(profile is EX or profile is JP, 'built-in Cobra profile required')
        self.clients = tuple(clients)
        require(len(self.clients) == 2 and len({endpoint_key(p.endpoint) for p in self.clients}) == 2, 'two distinct endpoints required')
        self.profile = profile
        self.tx, self.rx, self.ctx, self.flags = (x + profile.data_delta for x in (TX, RX, CTX, FLAGS))
        self.observer = ArcadeObserver(profile)
        self.identity = None
        self.failed = False

    def inspect(self, p, role):
        s = self.observer.sample(p)
        require(s['status'] == 1 and s['selector'] == role, 'paused native roles 0 and 1 required')
        address, digest = STOCK_SCHEDULERS[self.profile.id]
        require(hashlib.sha256(read(p, address, 288)).hexdigest() == digest, 'original scheduler required')
        address, digest = STOCK_SCHEDULERS[self.profile.id]
        require(hashlib.sha256(read(p, address, 288)).hexdigest() == digest, 'original scheduler required')
        require(s['local_port'] == s['peer_port'] == 0 and s['transport_words'][2:] == [0xffffffff]*3, 'native connection already active')
        require((s['flags'] & ~0x60) == (1 if role == 0 else 9), 'native transport state changed')
        require(s['tx_source'] == self.tx and s['rx_destination'] == self.rx and s['rx_length_field'] == 0 and s['alternate_rx_length_field'] == 0, 'buffer contract changed')
        c = read(p, self.ctx, 0x60)
        mode, state, command, good = struct.unpack_from('<4I', c)
        n = s['tx_length_field']
        require(mode in (2,3) and 8 <= n <= 2046, 'unsupported context/length')
        source = read(p, self.tx, (n+2)&~3)[:n-1]
        require(source[:2] == self.profile.packet_header and source[4] == mode, 'native source header changed')
        require(read(p, self.tx, (n+2)&~3)[:n-1] == source, 'unstable source')
        rx_header = read(p,self.rx,4).hex()
        require(self.observer.check(p) == (tuple(s['identity']), 1), 'VM state changed during inspect')
        rx_header = read(p,self.rx,4).hex()
        require(self.observer.check(p) == (tuple(s['identity']), 1), 'VM state changed during inspect')
        return dict(identity=tuple(s['identity']),mode=mode,state=state,command=command,good=good,
                    frame_counter=struct.unpack_from('<H', c, 16)[0],expected=c[0x4d],ack=c[0x4e],
                    rx_header=rx_header,flags=s['flags'],source_bytes=len(source),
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
            start = [p.read(ee_address(self.ctx+16)) & 65535 for p in self.clients]
            for _ in range(max_steps):
                now = [p.read(ee_address(self.ctx+16)) & 65535 for p in self.clients]
                delta = [(n-s)&65535 for n,s in zip(now,start)]
                require(all(d <= 1 for d in delta), 'multiple packet cycles')
                require(all(self.observer.check(p)[1] == 1 for p in self.clients), 'VM not paused')
                if all(d == 1 for d in delta): return
                advance(tuple(i for i,d in enumerate(delta) if d == 0))
            now = [p.read(ee_address(self.ctx+16)) & 65535 for p in self.clients]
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
            payload = decode(encode(rows[1-i][1], self.profile.packet_header), self.profile.packet_header)
            n = (len(payload)+3)&~3
            old = read(p,self.rx,n)
            plans.append((payload + old[len(payload):],before[i]['flags'] | 0x60))
        for i,p in enumerate(self.clients):
            require(self.inspect(p,i)[0] == before[i], 'context changed before write')
            data,flags = plans[i]
            p.call(commands(self.rx,data)+commands(self.flags,struct.pack('<I',flags)))
            require(read(p,self.rx,len(data)) == data and p.read(ee_address(self.flags)) == flags, 'write readback failed')
        step()
        after = [r[0] for r in self.inspect_pair()]
        require(all(r['rx_header'][:4] == '0000' for r in after), 'peer header not consumed')
        require(all((b['frame_counter']-a['frame_counter'])&65535 == 1 for a,b in zip(before,after)), 'native packet frame counter not +1')
        receipts = []
        for i in range(2):
            peer = rows[1-i][1]
            check_receipt(before[i], after[i], peer, self.profile.packet_header)
            expected = before[i]['expected']
            relation = ('expected' if peer[6] == expected else
                        'previous' if peer[6] == ((expected - 1) & 255) else 'other')
            receipts.append(dict(peer_ack=peer[5], peer_sequence=peer[6],
                                 sequence_relation=relation))
        return {'before':before,'after':after,'receipts':receipts}
