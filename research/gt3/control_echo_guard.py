"""Research-only detection of repeated original GT3 PFIM echo storms.

No PFIM acknowledgements are suppressed. Crossing the threshold faults the
whole resident-host session and requires all disposable guest processes to
be terminated. Identical controls *might* be legitimate on real hardware:
this is a conservative experimental containment policy, not a faithful
definition of the retail i.LINK broadcast protocol.
"""
from collections import deque
import time

PFIM_CONTROL = bytes.fromhex('4002000000000000')


class ControlStorm(RuntimeError):
    pass


class ControlEchoGuard:
    def __init__(self, *, clock=time.monotonic, window_seconds=5.0,
                 max_identical=24):
        if not 0 < window_seconds <= 30:
            raise ValueError('invalid finite control window')
        if type(max_identical) is not int or not 1 <= max_identical <= 256:
            raise ValueError('invalid control threshold')
        self.clock = clock
        self.window_seconds = window_seconds
        self.max_identical = max_identical
        self.history = {}
        self.last_ids = {}
        self.faulted = False

    def observe(self, peer, request_id, selector, payload):
        if self.faulted:
            raise ControlStorm('previous GT3 PFIM feedback fault is terminal')
        if (type(peer) is not int or not 0 <= peer < 8
                or type(request_id) is not int or not 0 < request_id < 0x80000000
                or type(selector) is not int or not 0 <= selector <= 0xffffffff
                or type(payload) is not bytes):
            self.faulted = True
            raise ControlStorm('malformed observed GT3 PFIM request')
        last = self.last_ids.get(peer, 0)
        if request_id <= last:
            self.faulted = True
            raise ControlStorm('stale or replayed GT3 PFIM request ID')
        self.last_ids[peer] = request_id
        if selector != 0 or payload != PFIM_CONTROL:
            return
        now = self.clock()
        q = self.history.setdefault(peer, deque())
        if q and now < q[-1]:
            self.faulted = True
            raise ControlStorm('nonmonotonic PFIM observation clock')
        while q and now - q[0] > self.window_seconds:
            q.popleft()
        q.append(now)
        if len(q) > self.max_identical:
            self.faulted = True
            raise ControlStorm(
                f'possible GT3 PFIM/PFWE echo loop on peer {peer}: '
                f'{len(q)} identical controls in {self.window_seconds:g}s')


