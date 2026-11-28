"""PH-06 one-shot, operator-armed GT3 membership queue.

The worker is serviced on the existing hub owner thread, after hub.tick().
Arming never writes native state. Waiting cannot authorize a resize; the
current MembershipPolicy and native drain must both pass immediately before
Gt3Staging.resize(), which repeats them. No implicit join, retry or hot-plug.
"""
from dataclasses import dataclass
import math
import time

from .discovery import normalize_endpoint
from .gt3_menu import IDENTITY


@dataclass(frozen=True)
class QueueStatus:
    state: str = 'idle'
    reason: str = 'not armed'
    desired: tuple = ()
    session: int | None = None


@dataclass(frozen=True)
class _Plan:
    session: int
    driver: object
    desired: tuple
    existing: tuple
    tokens: tuple
    additions: tuple  # (endpoint, source session, driver, token)
    protocol_generation: int
    deadline: float


class QueuedMembership:
    """One armed transaction, bound to immutable owner/session generations."""
    def __init__(self, staging, *, clock=time.monotonic, interval=.25,
                 max_wait=600., ack_timeout=90.):
        if (not callable(clock) or not all(isinstance(v, (int, float)) and
                math.isfinite(v) and v > 0 for v in (interval, max_wait, ack_timeout))
                or interval > max_wait):
            raise ValueError('positive bounded membership queue settings required')
        self.staging, self.clock = staging, clock
        self.interval, self.max_wait, self.ack_timeout = interval, max_wait, ack_timeout
        self._plan = None
        self._ack = None
        self._next = 0.
        self.status = QueueStatus()

    def _finish(self, state, reason):
        previous = self.status
        self._plan = self._ack = None
        self.status = QueueStatus(state, reason, previous.desired, previous.session)
        return self.status

    def abandon(self, reason='membership request invalidated'):
        if self._plan is None and self._ack is None:
            return self.status
        return self._finish('invalidated', reason)

    def cancel(self, reason='cancelled by operator'):
        if self._ack is not None:
            raise RuntimeError('cannot cancel a native resize awaiting acknowledgement')
        return self._finish('cancelled', reason)

    def arm(self, endpoints, *, operator_confirmed=False):
        if operator_confirmed is not True:
            raise ValueError('explicit operator confirmation required')
        if self._plan is not None or self._ack is not None:
            raise RuntimeError('membership transaction already queued or awaiting acknowledgement')
        s, h = self.staging, self.staging.hub
        s.reap()
        if (h.closed or h.cleanup_failed or h._session_cleanup_uncertain or
                h._reset_requested.is_set() or s.active is None):
            raise RuntimeError('active healthy GT3 hub session required')
        sid, driver = s.active
        session = h._sessions.get(sid)
        selected = s.admission._selected()
        if (driver.state != 'resident' or driver.cohort.state != 'resident'
                or session is None or session.driver is not driver or selected is None
                or selected.selected.identity != IDENTITY):
            raise RuntimeError('exact resident selected GT3 cohort required')
        desired = tuple(normalize_endpoint(n) for n in endpoints)
        existing = tuple(session.endpoints)
        if (not 2 <= len(desired) <= selected.selected.nodes or
                len(set(desired)) != len(desired) or desired == existing or
                not set(desired).intersection(existing) or
                not set(desired).issubset(set(existing) | set(s.stages))):
            raise ValueError('different 2..capacity cohort with retained members and staged additions required')
        if len(driver.nodes) != len(existing):
            raise RuntimeError('native and hub cohort size differ')
        for token in session.tokens:
            if token.connection_epoch is None or not h.lease_current(sid, token):
                raise RuntimeError('resident token lost before arming')
        additions = []
        for name in desired:
            if name not in existing:
                source_sid, stage = s.stages[name]
                source = h._sessions.get(source_sid)
                if (stage.state != 'staged' or stage.node is None or source is None
                        or source.driver is not stage or source.endpoints != (name,)
                        or len(source.tokens) != 1 or not h.lease_current(source_sid, source.tokens[0])):
                    raise RuntimeError('fresh staged addition unavailable')
                stage.node.verify_staged()
                additions.append((name, source_sid, stage, source.tokens[0]))
        self._plan = _Plan(sid, driver, desired, existing, tuple(session.tokens),
                           tuple(additions), selected.generation, self.clock()+self.max_wait)
        self._next = 0.
        self.status = QueueStatus('queued', 'awaiting safe native boundary', desired, sid)
        return self.status

    def _unchanged(self, plan):
        s, h = self.staging, self.staging.hub
        s.reap()
        if (h.closed or h.cleanup_failed or h._session_cleanup_uncertain or
                h._reset_requested.is_set() or s.active != (plan.session, plan.driver)):
            return False
        session = h._sessions.get(plan.session)
        selected = s.admission._selected()
        if (session is None or session.driver is not plan.driver
                or session.endpoints != plan.existing or session.tokens != plan.tokens
                or plan.driver.state != 'resident' or plan.driver.cohort.state != 'resident'
                or selected is None or selected.generation != plan.protocol_generation
                or selected.selected.identity != IDENTITY):
            return False
        if not all(h.lease_current(plan.session, t) for t in plan.tokens):
            return False
        for name, sid, stage, token in plan.additions:
            source = h._sessions.get(sid)
            if (s.stages.get(name) != (sid, stage) or stage.state != 'staged'
                    or source is None or source.driver is not stage
                    or source.endpoints != (name,) or source.tokens != (token,)
                    or not h.lease_current(sid, token)):
                return False
        return True

    def _fail_ack(self, reason, *, dispose=False):
        """An uncertain native transition must not retain writable guests."""
        if dispose:
            try:
                self.staging.stop()
            except Exception:
                return self._finish('failed', reason + '; cleanup unconfirmed')
        return self._finish('failed', reason)

    def service(self):
        """Call after hub.tick() on the owner thread. Never poll emulator itself."""
        s = self.staging
        if self._ack is not None:
            sid, driver, transition, deadline = self._ack
            if (s.active != (sid, driver) or driver.state != 'resident'
                    or driver.cohort.state != 'resident'):
                return self._fail_ack('native resize cohort lost before acknowledgement')
            session = s.hub._sessions.get(sid)
            if (session is None or session.driver is not driver
                    or tuple(session.endpoints) != self.status.desired
                    or len(session.tokens) != len(self.status.desired)
                    or not all(s.hub.lease_current(sid, token) for token in session.tokens)):
                return self._fail_ack('native resize lease changed before acknowledgement', dispose=True)
            if getattr(driver.cohort, '_lobby_transition', None) is not transition:
                return self._fail_ack('native resize acknowledgement identity changed', dispose=True)
            if transition.acknowledged is True:
                return self._finish('acknowledged', 'all native members accepted new topology')
            if self.clock() >= deadline:
                return self._fail_ack('native ACK timeout; owned cohort disposed', dispose=True)
            return self.status
        plan = self._plan
        if plan is None:
            return self.status
        now = self.clock()
        if now >= plan.deadline:
            return self._finish('expired', 'membership request expired without a safe boundary')
        if not self._unchanged(plan):
            return self._finish('invalidated', 'session, protocol or owned connection generation changed')
        if now < self._next:
            return self.status
        self._next = now + self.interval
        snapshot = s.menu_snapshot(plan.session)
        observation = snapshot.observation
        if observation is not None and observation.transport.frame_history:
            return self._finish('invalidated', 'post-PFIS automatic resizing is not qualified')
        if (observation is None or observation.transport.phase == 'unknown'
                or (snapshot.stable_samples < 2 and snapshot.stable_link_arming < 2)):
            self.status = QueueStatus('waiting', 'fresh repeated paused menu evidence required',
                                      plan.desired, plan.session)
            return self.status
        decision = s.check_membership(plan.desired, operator_confirmed=True)
        if not decision.eligible:
            self.status = QueueStatus('waiting', decision.reason, plan.desired, plan.session)
            return self.status
        if (decision.session != plan.session or decision.desired != plan.desired
                or decision.protocol_generation != plan.protocol_generation or
                tuple(decision.tokens[:len(plan.tokens)]) != plan.tokens or
                tuple(decision.tokens[len(plan.tokens):]) != tuple(x[3] for x in plan.additions)):
            return self._finish('invalidated', 'preflight changed identity of queued cohort')
        # Consume the request before the irreversible native/lease transaction.
        # A transient failure or native write failure is never automatically retried.
        self._plan = None
        try:
            transition = s.resize(plan.desired, operator_confirmed=True)
        except Exception as exc:
            return self._finish('failed', 'one-shot native resize failed: ' + type(exc).__name__)
        self._ack = (plan.session, plan.driver, transition, self.clock()+self.ack_timeout)
        self.status = QueueStatus('awaiting_ack', 'resume members for native RESET/STATUS acknowledgement',
                                  plan.desired, plan.session)
        return self.status
