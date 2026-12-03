"""Explicit, bounded local stock Cobra EX/JP continuous session.

Start two independent, disposable PCSX2X6 profiles with complementary native
PCB IDs and matching game options. No window automation, frame steps or saves.
This is experimental: PINE reads/writes are not atomic. On failure or stop,
close/restart both VMs; never attach a second relay to the same VMs.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys
import time

from arcade_profiles import EX, JP, identify, ee_address as A
from pine_sol import Pine
from virtual_nodes import endpoint_key
from research.cobra_live_profile import LiveMap
from research.cobra_continuous_ex_jp_candidate import run


class RevisionMismatch(RuntimeError):
    """Recognized but incompatible cabinet revisions; never initialize."""


class CabinetOrderChanged(RuntimeError):
    """Native cabinet assignment changed during startup; never initialize."""


class Startup:
    def __init__(self, clients, profile=None):
        self.clients = self.input_clients = tuple(clients)
        self.order = None
        if len(self.clients) != 2 or len({endpoint_key(p.endpoint) for p in self.clients}) != 2:
            raise ValueError('two distinct local PINE endpoints required')
        if profile is not None and profile is not EX and profile is not JP:
            raise ValueError('built-in Cobra revision required')
        self.requested_profile = profile
        self.detected_profile = None
        self.map = None
        self.attempted = False
        self.readiness_counts = Counter()
        self.length_counts = [Counter(), Counter()]
        self.last_rows = []
        self.last_reason = 'not yet observed'
        self.short_idle_since = [None, None]
        self.short_idle_advisories = {}
        # Admission keys on native link state (mode 2 / state 0x201 / flags 1,
        # pristine RX, stable framed TX) via LiveMap.cold_plan, not on one
        # packet mix. 13-byte boot/idle frames are legitimate: 2 IN 1 cabinets
        # need mode 3 during their boot check while still sending 13 bytes,
        # and a reader-on cabinet sends 13 bytes until its reader answers.
        # PINE_COBRA_REQUIRE_55=1 restores the old 55-byte gate as a control.
        self.required_length = 55 if os.environ.get('PINE_COBRA_REQUIRE_55') == '1' else None

    def readiness_evidence(self):
        return {'revision': getattr(self.detected_profile, 'id', None),
                'attempted': self.attempted, 'last_reason': self.last_reason,
                'cabinet_endpoints': [p.endpoint for p in self.clients],
                'observations': dict(self.readiness_counts),
                'lengths_by_pcb': [dict(c) for c in self.length_counts],
                'last_rows': self.last_rows,
                'required_length': self.required_length,
                'startup_advisories': list(self.short_idle_advisories.values())}

    def _not_ready(self, reason):
        self.last_reason = reason
        self.readiness_counts[reason] += 1
        return None

    def _advise_short_idle(self, now):
        """Operator guidance only; never infer UART state from packet length.

        Require repeated observations of the original EX cold idle state.
        No extra PINE operations, config changes or readiness exceptions.
        """
        for i in range(2):
            row = self.last_rows[i] if len(self.last_rows) == 2 else {}
            short_idle = (self.detected_profile is EX and
                          self.last_reason != 'ready' and
                          row.get('length') == 13 and row.get('mode') == 2 and
                          row.get('state') == 0x201 and row.get('flags') == 1)
            if not short_idle:
                self.short_idle_since[i] = None
                continue
            if self.short_idle_since[i] is None:
                self.short_idle_since[i] = now
            duration = now - self.short_idle_since[i]
            if duration < 2 or i in self.short_idle_advisories:
                continue
            message = ('Persistent 13-byte EX cold-idle packets; check the cabinet screen '
                       'for CARD R/W LINK ERROR. In link-only testing, use native reader-off '
                       'settings in disposable profiles or acknowledge the error if offered. '
                       'With readers enabled, check the native reader handshake. '
                       'Packet length alone does not prove a reader fault.')
            self.short_idle_advisories[i] = {
                'pcb': i + 1, 'endpoint': self.clients[i].endpoint,
                'observed_seconds': round(duration, 3),
                'classification': 'possible_reader_startup_block',
                'message': message,
            }
            print(f'COBRA STARTUP PCB{i+1} port={self.clients[i].endpoint}: {message}', flush=True)

    def detect(self):
        profiles = [identify(p) for p in self.input_clients]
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

    def order_clients(self):
        profile = self.detected_profile
        roles = tuple(p.read(A(profile.selector)) for p in self.input_clients)
        if sorted(roles) != [0, 1]:
            if self.order is not None:
                raise CabinetOrderChanged(f'native cabinet assignment lost: {roles}; restart both VMs')
            raise RuntimeError(f'cabinet IDs not complementary: {roles}')
        order = (roles.index(0), roles.index(1))
        if self.order is not None and self.order != order:
            raise CabinetOrderChanged('native cabinet order changed; restart both VMs')
        self.order = order
        self.clients = tuple(self.input_clients[i] for i in order)

    def observe(self):
        self.detect()
        self.order_clients()
        m = self.map
        identities = [m.guard(p, i) for i, p in enumerate(self.clients)]
        if identities[0] != identities[1]:
            raise RuntimeError('pair identity mismatch')
        rows = [m.state(p) for p in self.clients]
        mirrors = [p.read(A(m.mirror)) for p in self.clients]
        self.last_rows = [{k:r[k] for k in ('counter','length','mode','state','flags','good',
                                              'rx_cursor','tx_cursor','expected') if k in r} for r in rows]
        for counts, row in zip(self.length_counts, rows):
            length = row['length']
            counts[str(length) if 0 <= length <= 2048 else 'out_of_range'] += 1
        if not all(r['counter'] >= 250 for r in rows):
            return self._not_ready('counter_below_250')
        if self.required_length is not None and not all(r['length'] == self.required_length for r in rows):
            return self._not_ready('length_not_55')
        skew = ((rows[0]['counter'] - rows[1]['counter'] + 32768) & 65535) - 32768
        if abs(skew) > 120:
            return self._not_ready('counter_skew')
        plans = [m.cold_plan(r, i, mirrors[i]) for i, r in enumerate(rows)]
        if any(m.state(p) != r for p, r in zip(self.clients, rows)):
            return self._not_ready('snapshot_changed')
        self.last_reason = 'ready'
        self.readiness_counts['ready'] += 1
        return identities, rows, mirrors, plans

    def initialize(self, timeout=130, *, check_only=False, clock=time.monotonic, sleep=time.sleep,
                   health=lambda: None, before_write=lambda: None):
        if type(timeout) is not int or not 1 <= timeout <= 300:
            raise ValueError('startup timeout must be 1-300 seconds')
        if self.attempted:
            raise RuntimeError('initialization already attempted; restart both VMs')
        deadline = clock() + timeout
        reason = 'not yet ready'
        while clock() < deadline:
            health()
            try:
                observation = self.observe()
            except (RevisionMismatch, CabinetOrderChanged):
                raise
            except (OSError, EOFError, RuntimeError, ValueError) as exc:
                reason = str(exc)
                self.last_reason = reason
                self.readiness_counts['observation_error'] += 1
                observation = None
            if observation is None:
                reason = self.last_reason
                self._advise_short_idle(clock())
                sleep(.02)
                continue
            identities, before, mirrors, plans = observation
            result = {'revision': self.detected_profile.id, 'identity': identities,
                      'before': before, 'mirrors': mirrors,
                      'check_only': check_only,
                      'cabinet_endpoints': [p.endpoint for p in self.clients]}
            if check_only:
                return result
            # The last repeated observation and the write are not a transaction.
            # No retry after ANY attempted write, including a lost reply.
            health()
            before_write()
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
    parser.add_argument('endpoints', nargs='*', help='two local PINE endpoints, in either order')
    parser.add_argument('--pcb1', help='first endpoint (legacy syntax; native roles detected)')
    parser.add_argument('--pcb2', help='second endpoint (legacy syntax; native roles detected)')
    parser.add_argument('--startup-timeout', type=int, default=130)
    parser.add_argument('--seconds', type=int, default=180)
    parser.add_argument('--evidence', required=True, type=Path, help='new private trace directory')
    parser.add_argument('--check-only', action='store_true', help='inspect cold readiness without writes')
    parser.add_argument('--confirm-disposable', action='store_true', required=True)
    args = parser.parse_args(argv)
    if not 1 <= args.startup_timeout <= 300 or not 1 <= args.seconds <= 1800:
        parser.error('startup timeout 1-300 seconds; run duration 1-1800 seconds')
    if args.endpoints:
        if len(args.endpoints) != 2 or args.pcb1 is not None or args.pcb2 is not None:
            parser.error('supply exactly two positional endpoints or both --pcb1/--pcb2')
        endpoints = args.endpoints
    else:
        if args.pcb1 is None or args.pcb2 is None:
            parser.error('two local PINE endpoints required')
        endpoints = (args.pcb1, args.pcb2)
    clients = []
    from platforms import get_backend
    backend = get_backend()
    if not backend.capabilities.private_file_permissions:
        parser.error('continuous Cobra requires verified private file permissions')
    old_umask = backend.private_umask()
    try:
        args.evidence.mkdir(mode=0o700)
        for endpoint in endpoints:
            clients.append(Pine(endpoint))
        startup = Startup(clients, {'auto': None, 'ex': EX, 'jp': JP}[args.revision])
        result = startup.initialize(args.startup_timeout, check_only=args.check_only)
        (args.evidence/'initialization.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
        print(f'Detected Cobra revision: {startup.detected_profile.title}', flush=True)
        print(f'PCB1 Cobra: {startup.clients[0].endpoint}; PCB2 Lady: {startup.clients[1].endpoint}', flush=True)
        if args.check_only:
            print('cold readiness observed; no writes performed', flush=True)
            return 0
        print('native initialization applied; starting experimental continuous relay', flush=True)
        run(startup.clients, args.evidence, args.seconds, profile=startup.map.profile, cold=True)
        print('bounded relay ended; stop/restart both VMs before another session', flush=True)
        return 0
    except (OSError, EOFError, RuntimeError, ValueError, KeyboardInterrupt) as exc:
        print(f'Cobra session stopped: {exc}; restart both disposable VMs before retrying', file=sys.stderr)
        return 1
    finally:
        for p in clients:
            p.close()
        backend.restore_umask(old_umask)


if __name__ == '__main__':
    raise SystemExit(main())
