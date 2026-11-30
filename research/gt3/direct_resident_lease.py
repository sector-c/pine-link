"""Read-only, non-owning GT3 resident lifecycle evidence for stock PINE.

This is a *monitor*, not a writable lease or reconnection protocol. It does
not launch, pause, patch, stop, or terminate the emulator. A matching sample
cannot authenticate a VM reset/save-state epoch, nor prove cache coherency or
exclusive callback delivery. Once uncertainty is observed the monitor stays
faulted for its lifetime and will not silently bless a new adapter.
"""
from dataclasses import asdict, dataclass

from research.gt3.hook_transaction import IDENTITY
from research.gt3.mailbox_host import MAGIC
from research.gt3.native_boundary import _CONTEXT, _FIELDS


class ResidentLost(RuntimeError):
    """Resident state was not proven; never implicitly restart or replay."""


@dataclass(frozen=True)
class ResidentSnapshot:
    generation: int
    handler: int
    thread: int
    heartbeat: int
    returned_id: int
    event_state: int
    state: str
    # Always false: this probe is deliberately not the installation or
    # callback-publishing authority, even for a stable-running guest.
    write_authorized: bool = False
    reset_epoch_proven: bool = False


class DirectResidentLease:
    """Monitor a preinstalled research adapter via an already-pinned peer.

    Caller must own and close only the PINE IPC connection, not the emulator.
    The expected handler comes from a separately audited adapter build; the
    expected generation is an explicit nonzero value chosen before staging.
    Both are comparison inputs, not independently verified by this monitor.
    """

    def __init__(self, peer, *, generation, handler, mailbox):
        if (type(generation) is not int or not 0 < generation <= 0xffffffff
                or type(handler) is not int or not 0x100000 <= handler < 0x2000000
                or handler % 4 or type(mailbox) is not int
                or mailbox % 64 or not 0x100000 <= mailbox <= 0x1ff0000):
            raise ValueError('nonzero generation, aligned handler and mailbox required')
        self.peer = peer
        self.generation = generation
        self.handler = handler
        self.mailbox = mailbox
        self.thread = None
        self.heartbeat = None
        self.returned_id = 0
        self.ready = False
        self.faulted = False

    def _fail(self, reason):
        self.faulted = True
        raise ResidentLost(reason)

    def _sample(self):
        self.peer.verify()
        if self.peer.info() != (IDENTITY, 0):
            self._fail('guest not running the same GT3 generation')
        base = self.mailbox
        addresses = (
            _CONTEXT + _FIELDS['magic0'],
            _CONTEXT + _FIELDS['magic1'],
            _CONTEXT + _FIELDS['server_handler'],
            base + 0xb00,  # worker magic
            base + 0xb04,  # readiness
            base + 0xb08,  # heartbeat
            base + 0xb14,  # worker thread
            base + 0xb18,  # adapter-build generation
            base + 0xb1c,  # PFWE handoff
            base + 0xb20,  # guest-returned event id
            base + 0xb24,  # guest-returned generation
            base + 0xb28,  # worker fault
            base + 0xa00,  # callback mailbox state
        )
        fields = tuple(self.peer.words(addresses))
        self.peer.verify()
        if len(fields) != len(addresses) or any(type(v) is not int or not 0 <= v <= 0xffffffff for v in fields):
            self._fail('invalid resident data')
        if self.peer.info() != (IDENTITY, 0):
            self._fail('guest changed state during resident observation')
        return fields

    def observe(self):
        if self.faulted:
            raise ResidentLost('resident evidence faulted; no implicit reattach')
        try:
            first = self._sample()
            second = self._sample()
            for row in (first, second):
                (magic0, magic1, handler, worker_magic, ready, heartbeat,
                 thread, generation, handoff, returned_id, returned_gen,
                 fault, event_state) = row
                if ((magic0, magic1) != (0xac1dcafe, 0xdeadbeaf)
                        or handler != self.handler or worker_magic != MAGIC
                        or ready != 1 or handoff != 1
                        or thread == 0 or thread >= 256
                        or generation != self.generation or fault != 0
                        or event_state not in (0, 1)
                        or (returned_id != 0 and returned_gen != self.generation)):
                    self._fail('resident generation, registration, worker or acknowledgement invalid')
            # Unlike a full-buffer comparison, heartbeat may legitimately
            # advance between samples. It must never go backwards.
            for ix in (2, 6, 7, 8):
                if first[ix] != second[ix]:
                    self._fail('resident ownership changed during sample')
            if second[5] < first[5]:
                self._fail('worker heartbeat regressed during sample')
            if self.thread is not None and second[6] != self.thread:
                self._fail('resident worker replaced')
            if self.heartbeat is not None and first[5] < self.heartbeat:
                self._fail('worker heartbeat regressed since prior sample')
            if first[9] < self.returned_id or second[9] < first[9]:
                self._fail('native callback acknowledgement regressed')
            # Do not call an observed ACK "delivered". The guest handler
            # effects and this host's publication ownership are separate.
            advanced = self.heartbeat is not None and second[5] > self.heartbeat
            self.thread = second[6]
            self.heartbeat = second[5]
            self.returned_id = second[9]
            # A previous heartbeat is historical, not current readiness.
            self.ready = advanced
            return ResidentSnapshot(self.generation, self.handler, self.thread,
                                    self.heartbeat, self.returned_id, second[12],
                                    'observed-active' if self.ready else 'waiting-heartbeat')
        except ResidentLost:
            raise
        except (OSError, EOFError, RuntimeError, ValueError) as exc:
            self._fail(f'resident transport or snapshot lost: {exc}')


def main(argv=None):
    """Bounded read-only observer for a *previously installed* research guest."""
    import argparse
    import json
    import math
    import sys
    import time
    from pathlib import Path

    from pine_sol import Pine
    from platforms.linux import LinuxBackend
    from research.gt3.direct_attachment import _Pinned

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('endpoint', help='absolute local Linux Unix PINE socket')
    parser.add_argument('--generation', type=lambda s: int(s, 0), required=True)
    parser.add_argument('--handler', type=lambda s: int(s, 0), required=True)
    parser.add_argument('--mailbox', type=lambda s: int(s, 0), required=True)
    parser.add_argument('--seconds', type=float, default=10)
    parser.add_argument('--interval', type=float, default=.2)
    args = parser.parse_args(argv)
    if not 0 < args.seconds <= 600 or not math.isfinite(args.seconds):
        parser.error('bounded runtime must be 0 < seconds <= 600')
    if not .05 <= args.interval <= 5 or not math.isfinite(args.interval):
        parser.error('poll interval must be 0.05..5 seconds')
    path = Path(args.endpoint)
    if (sys.platform != 'linux' or not path.is_absolute() or path.is_symlink()):
        parser.error('Linux absolute local Unix socket required')
    try:
        peer = _Pinned(str(path.resolve()), LinuxBackend(), Pine)
        try:
            lease = DirectResidentLease(peer, generation=args.generation,
                                        handler=args.handler, mailbox=args.mailbox)
            end = time.monotonic() + args.seconds
            last = None
            while time.monotonic() < end:
                row = lease.observe()
                if row.state != last:
                    print(json.dumps(asdict(row), sort_keys=True), flush=True)
                    last = row.state
                time.sleep(min(args.interval, max(0, end-time.monotonic())))
            if not lease.ready:
                raise ResidentLost('worker heartbeat never advanced during bounded observation')
            return 0
        finally:
            peer.close()  # Only this IPC connection; NEVER the emulator.
    except (OSError, EOFError, ValueError, RuntimeError) as exc:
        print(json.dumps({'resident_lost': str(exc), 'write_authorized': False}),
              flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
