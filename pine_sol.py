"""PiNE.SOL (Socket Object Localizer): local PINE IPC and identity client."""
import struct, threading
import passive_timing as timing
from platforms import get_backend
P=lambda a:struct.pack('<BI',2,a)
W=lambda a,v:struct.pack('<BII',6,a,v)
def receive(s,n):
    b=bytearray()
    while len(b)<n:
        c=s.recv(n-len(b))
        if not c:raise EOFError('PINE disconnected')
        b.extend(c)
    return bytes(b)
class Pine:
    def __init__(self,endpoint, *, backend=None):
        self._backend = get_backend() if backend is None else backend
        self.endpoint=str(endpoint)
        self._lock=threading.Lock()
        self._socket=None
        self._epoch=0
        self._pinned_epoch=None
    def _connect(self):
        if self._pinned_epoch is not None:
            raise RuntimeError('leased PINE connection lost; reconnect forbidden')
        s=self._backend.connect(self.endpoint)
        self._socket=s
        self._epoch+=1
        return s
    def _close_locked(self):
        s,self._socket=self._socket,None
        if s is not None:
            s.close()
    def close(self):
        with self._lock:
            self._close_locked()
    def connection_snapshot(self):
        """Return current transport epoch and verified peer PID, if available."""
        with timing.timed_lock(self._lock, self.endpoint, 'connection_snapshot'):
            s=self._socket
            if s is None:return None
            pid=self._backend.peer_pid(s)
            return self._epoch,pid
    def connection_process_snapshot(self):
        """Full generation evidence for explicitly opted-in transport backends.

        The process evidence query (on Windows a TCP table walk, about 0.5 ms
        median and up to about 17 ms) runs OUTSIDE the PINE lock, so it never
        stalls another thread's PINE exchange on this connection. The socket
        and epoch are captured under the lock and confirmed unchanged after the
        query; any change returns None, which every caller treats as a failed
        identity check (fail closed).
        """
        with timing.timed_lock(self._lock, self.endpoint, 'connection_process_snapshot'):
            s, epoch = self._socket, self._epoch
            if s is None:
                return None
            if getattr(self._backend, 'full_process_evidence', False) is not True:
                raise RuntimeError('full process evidence unavailable')
        try:
            identity, owned = self._backend.peer_process_evidence(s)
        except OSError:
            # The socket may have been closed by a concurrent failed exchange.
            return None
        with self._lock:
            if self._socket is not s or self._epoch != epoch:
                return None
        return epoch, identity, owned
    def connection_is_pinned(self,epoch):
        with timing.timed_lock(self._lock, self.endpoint, 'connection_is_pinned'):
            return self._socket is not None and self._epoch==epoch and self._pinned_epoch==epoch
    def pin_connection(self,epoch):
        with self._lock:
            if self._socket is None or self._epoch!=epoch or self._pinned_epoch is not None:
                raise RuntimeError('PINE connection generation unavailable')
            self._pinned_epoch=epoch
    def unpin_connection(self,epoch):
        with self._lock:
            if self._pinned_epoch!=epoch:raise RuntimeError('PINE lease generation mismatch')
            self._pinned_epoch=None
    def call(self,c):
        # PINE has no request IDs; one complete exchange at a time per endpoint.
        exchange_start=exchange_end=None
        success=False
        try:
            with timing.timed_lock(self._lock, self.endpoint, 'call'):
                try:
                    s=self._socket if self._socket is not None else self._connect()
                    exchange_start=timing.now()
                    s.sendall(struct.pack('<I',len(c)+4)+c)
                    n=struct.unpack('<I',receive(s,4))[0]
                    if not 5<=n<=65536:raise RuntimeError('Bad PINE reply length')
                    r=receive(s,n-4)
                    if r[0]:raise RuntimeError('PINE rejected command')
                    exchange_end=timing.now()
                    success=True
                    return r[1:]
                except BaseException:
                    if exchange_start is not None:exchange_end=timing.now()
                    # A failed write may already have reached the guest. Never replay it.
                    # The next explicit call may reconnect (e.g. verified restoration).
                    self._close_locked()
                    raise
        finally:
            if timing.ENABLED and exchange_start is not None and exchange_end is not None:
                timing.record('pine_exchange', endpoint=self.endpoint,
                              start_ns=exchange_start, end_ns=exchange_end,
                              duration_ns=exchange_end-exchange_start, success=success)
    def read(self,a):
        raw=self.call(P(a))
        if len(raw)!=4:raise RuntimeError('Unexpected word length')
        return struct.unpack('<I',raw)[0]
    def block(self,a,n):
        if n%4:raise ValueError('word aligned read required')
        result=self.call(b''.join(P(i) for i in range(a,a+n,4)))
        if len(result)!=n:raise RuntimeError('Unexpected block length')
        return result
    @staticmethod
    def _check_word_address(address):
        if type(address) is not int or not 0 <= address <= 0xfffffffc or address % 4:
            raise ValueError('unaligned or invalid PINE word address')

    def words(self, addresses):
        """Read explicit word addresses in order; not an atomic snapshot."""
        addresses = tuple(addresses)
        if len(addresses) > 1024:
            raise ValueError('too many PINE word addresses')
        for address in addresses:
            self._check_word_address(address)
        result = []
        for off in range(0, len(addresses), 128):
            batch = addresses[off:off + 128]
            raw = self.call(b''.join(P(a) for a in batch))
            if len(raw) != 4 * len(batch):
                self.close()
                raise RuntimeError('Unexpected batched word response length')
            result.extend(struct.unpack('<' + 'I' * len(batch), raw))
        return tuple(result)

    def write_words(self, entries):
        """Write ordered word batches; validate all input before any write.

        Partial application is possible. Never replay a failed batch. The
        caller must own the guest memory and contain any uncertain session.
        """
        entries = tuple((a, v) for a, v in entries)
        if len(entries) > 1024:
            raise ValueError('too many PINE word writes')
        for address, value in entries:
            self._check_word_address(address)
            if type(value) is not int or not 0 <= value <= 0xffffffff:
                raise ValueError('invalid PINE word value')
        for off in range(0, len(entries), 100):
            if self.call(b''.join(W(a, v) for a, v in entries[off:off + 100])):
                self.close()
                raise RuntimeError('Unexpected batched write response')

    def vm_status(self):
        """Read the standalone PINE VM status (0 running, 1 paused, 2 shutdown).

        Unlike combined game metadata, this command works while the VM is
        offline. Status observation does NOT serialize with emulator reset.
        """
        raw = self.call(b'\x0f')
        if len(raw) != 4:
            raise RuntimeError('Malformed PINE VM status')
        status = struct.unpack('<I', raw)[0]
        if status not in (0, 1, 2):
            raise RuntimeError('Unknown PINE VM status')
        return status

    def info(self):return parse_info(self.call(b'\x0c\x0d\x0e\x0f'))
    def identity(self):return self.info()[0]
    def status(self):return self.info()[1]
def parse_info(raw):
    pos=0;fields=[]
    for _ in range(3):
        if pos+4>len(raw):raise RuntimeError('Truncated PINE metadata')
        n=struct.unpack_from('<I',raw,pos)[0];pos+=4
        if not 1<=n<=1024 or pos+n>len(raw) or raw[pos+n-1]!=0:raise RuntimeError('Malformed PINE metadata')
        fields.append(raw[pos:pos+n-1].decode().lower());pos+=n
    if len(raw)-pos!=4:raise RuntimeError('Malformed PINE status')
    return tuple(fields),struct.unpack_from('<I',raw,pos)[0]
def discover(p):
    try:return p.info()
    except (OSError,EOFError,RuntimeError,ValueError,struct.error):return None
