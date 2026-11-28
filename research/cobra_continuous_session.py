"""Explicit, bounded local stock Cobra EX/JP continuous session.

Start two independent, disposable PCSX2X6 profiles with complementary native
PCB IDs and matching game options. No window automation, frame steps or saves.
This is experimental: PINE reads/writes are not atomic. On failure or stop,
close/restart both VMs; never attach a second relay to the same VMs.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import time

from arcade_profiles import EX, JP, identify, ee_address as A
from pine_go import Pine
from virtual_nodes import endpoint_key
from research.cobra_live_profile import LiveMap
from research.cobra_continuous_ex_jp_candidate import run


class RevisionMismatch(RuntimeError):
    """Recognized but incompatible cabinet revisions; never initialize."""


class Startup:
    def __init__(self, clients, profile=None):
        self.clients = tuple(clients)
        if len(self.clients) != 2 or len({endpoint_key(p.endpoint) for p in self.clients}) != 2:
            raise ValueError('two distinct local PINE endpoints required')
        if profile is not None and profile is not EX and profile is not JP:
            raise ValueError('built-in Cobra revision required')
        self.requested_profile = profile
        self.detected_profile = None
        self.map = None
        self.attempted = False

    def detect(self):
        profiles = [identify(p) for p in self.clients]
        if profiles[0] is not profiles[1]:
            raise RevisionMismatch(f'mixed Cobra revisions: {profiles[0].id} / {profiles[1].id}')
        profile = profiles[0]
        if self.requested_profile is not None and profile is not self.requested_profile:
            raise RevisionMismatch(f'expected {self.requested_profile.id}, detected {profile.id}')
        if self.detected_profile is not None and profile is not self.detected_profile:
            raise RevisionMismatch('Cobra revision changed during startup; restart both VMs')
        if self.detected_profile is None:
            self.map = LiveMap(profile)
            self.detected_profile = profile
        return profile

    def observe(self):
        self.detect()
        m = self.map
        identities = [m.guard(p, i) for i, p in enumerate(self.clients)]
        if identities[0] != identities[1]:
            raise RuntimeError('pair identity mismatch')
        rows = [m.state(p) for p in self.clients]
        mirrors = [p.read(A(m.mirror)) for p in self.clients]
        if not all(r['counter'] >= 250 and r['length'] == 55 for r in rows):
            return None
        skew = ((rows[0]['counter'] - rows[1]['counter'] + 32768) & 65535) - 32768
        if abs(skew) > 120:
            return None
        plans = [m.cold_plan(r, i, mirrors[i]) for i, r in enumerate(rows)]
        if any(m.state(p) != r for p, r in zip(self.clients, rows)):
            return None
        return identities, rows, mirrors, plans

    def initialize(self, timeout=130, *, check_only=False, clock=time.monotonic, sleep=time.sleep):
        if type(timeout) is not int or not 1 <= timeout <= 300:
            raise ValueError('startup timeout must be 1-300 seconds')
        if self.attempted:
            raise RuntimeError('initialization already attempted; restart both VMs')
        deadline = clock() + timeout
        reason = 'not yet ready'
        while clock() < deadline:
            try:
                observation = self.observe()
            except RevisionMismatch:
                raise
            except (OSError, EOFError, RuntimeError, ValueError) as exc:
                reason = str(exc)
                observation = None
            if observation is None:
                sleep(.02)
                continue
            identities, before, mirrors, plans = observation
            result = {'revision': self.detected_profile.id, 'identity': identities,
                      'before': before, 'mirrors': mirrors,
                      'check_only': check_only}
            if check_only:
                return result
            # The last repeated observation and the write are not a transaction.
            # No retry after ANY attempted write, including a lost reply.
            self.attempted = True
            for i, (p, plan) in enumerate(zip(self.clients, plans)):
                if p.call(plan):
                    raise RuntimeError('unexpected startup write reply')
                if p.read(A(self.map.flags)) != 0x61 + 8*i or p.read(A(self.map.mirror)) != i:
                    raise RuntimeError('startup readback failed')
            result['after'] = [self.map.state(p) for p in self.clients]
            return result
        raise RuntimeError(f'cold-start readiness timeout; no initialization attempted ({reason})')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', choices=('auto', 'ex', 'jp'), default='auto',
                        help='auto-detect loaded executable (default); ex/jp assert expected revision')
    parser.add_argument('--pcb1', required=True, help='Cobra local PINE socket or localhost TCP port')
    parser.add_argument('--pcb2', required=True, help='Lady local PINE socket or localhost TCP port')
    parser.add_argument('--startup-timeout', type=int, default=130)
    parser.add_argument('--seconds', type=int, default=180)
    parser.add_argument('--evidence', required=True, type=Path, help='new private trace directory')
    parser.add_argument('--check-only', action='store_true', help='inspect cold readiness without writes')
    parser.add_argument('--confirm-disposable', action='store_true', required=True)
    args = parser.parse_args(argv)
    if not 1 <= args.startup_timeout <= 300 or not 1 <= args.seconds <= 1800:
        parser.error('startup timeout 1-300 seconds; run duration 1-1800 seconds')
    clients = []
    old_umask = os.umask(0o077)
    try:
        args.evidence.mkdir(mode=0o700)
        for endpoint in (args.pcb1, args.pcb2):
            clients.append(Pine(endpoint))
        startup = Startup(clients, {'auto': None, 'ex': EX, 'jp': JP}[args.revision])
        result = startup.initialize(args.startup_timeout, check_only=args.check_only)
        (args.evidence/'initialization.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
        print(f'Detected Cobra revision: {startup.detected_profile.title}', flush=True)
        if args.check_only:
            print('cold readiness observed; no writes performed', flush=True)
            return 0
        print('native initialization applied; starting experimental continuous relay', flush=True)
        run(clients, args.evidence, args.seconds, profile=startup.map.profile, cold=True)
        print('bounded relay ended; stop/restart both VMs before another session', flush=True)
        return 0
    except (OSError, EOFError, RuntimeError, ValueError, KeyboardInterrupt) as exc:
        print(f'Cobra session stopped: {exc}; restart both disposable VMs before retrying', file=sys.stderr)
        return 1
    finally:
        for p in clients:
            p.close()
        os.umask(old_umask)


if __name__ == '__main__':
    raise SystemExit(main())
