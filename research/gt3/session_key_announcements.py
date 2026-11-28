"""Opt-in research hypothesis for GT3's observed repeated session-key traffic.

This is NOT retail i.LINK protocol semantics. It only coalesces the exact
USA 1.10 selector-zero key announcement seen in the 28082/28083 trace.
Every PFIM call still requires a normal completion; only an identical
outbound PFWE MESSAGE may be coalesced. No frame, reset, membership, or
other control is changed. RpcBus invokes this policy only for selector zero;
its counters therefore count selector-zero controls, not all PFIM traffic.
Default RpcBus behavior remains unmodified.
"""
from dataclasses import dataclass, field
import math
import time

OBSERVED_KEY = bytes.fromhex('4002000000000000')


@dataclass
class SessionKeyAnnouncements:
    generation: int = -1
    forwarded: int = 0
    coalesced: int = 0
    # None preserves the original per-generation experiment. A finite refresh
    # allows a fresh *actual guest request* after a receiver clears its queue
    # without changing topology. Never synthesize an announcement on a timer.
    refresh_seconds: float | None = None
    clock: object = field(default=time.monotonic, repr=False)
    _last: dict = field(default_factory=dict, init=False, repr=False)
    _sent_at: dict = field(default_factory=dict, init=False, repr=False)

    def __post_init__(self):
        if self.refresh_seconds is not None and (
                type(self.refresh_seconds) not in (int, float)
                or not math.isfinite(self.refresh_seconds)
                or not 0 < self.refresh_seconds <= 30):
            raise ValueError('invalid key refresh interval')
        if not callable(self.clock):
            raise ValueError('invalid monotonic clock')

    def forward(self, generation, peer, payload):
        if type(generation) is not int or generation < 0:
            raise ValueError('invalid topology generation')
        if type(peer) is not int or not 0 <= peer < 8:
            raise ValueError('invalid peer')
        if type(payload) is not bytes or len(payload) != 8:
            raise ValueError('invalid PFIM control payload')
        if generation < self.generation:
            raise RuntimeError('stale topology generation')
        if generation != self.generation:
            self._last.clear()
            self._sent_at.clear()
            self.generation = generation
        # Preserve other commands and key groups. A changed key in group 0
        # invalidates the earlier announcement, so A -> B -> A is forwarded.
        if payload[0] & 0xf0 == 0x40:
            key = (peer, payload[0] & 0x0f)
            previous = self._last.get(key)
            self._last[key] = payload
            if payload == OBSERVED_KEY:
                if self.refresh_seconds is None:
                    if previous == payload:
                        self.coalesced += 1
                        return False
                else:
                    now = self.clock()
                    last = self._sent_at.get(key)
                    if not math.isfinite(now) or (last is not None and now < last):
                        raise RuntimeError('invalid or regressing key refresh clock')
                    if previous == payload and last is not None and now-last < self.refresh_seconds:
                        self.coalesced += 1
                        return False
                    self._sent_at[key] = now
            else:
                self._sent_at.pop(key, None)
        self.forwarded += 1
        return True
