"""Fail-closed PH-06 membership authorization for already-owned GT3 nodes.

This is an explicit, non-writing policy gate. It does not resize a HubManager
lease, invoke a native RESET, or take custody of a newly staged process.
Its decisions are momentary and MUST be rechecked at the native commit point.
"""
from dataclasses import dataclass
from research.gt3.lobby_transition import _check_used
from .discovery import normalize_endpoint
from .gt3_menu import IDENTITY


@dataclass(frozen=True)
class MembershipDecision:
    eligible: bool
    reason: str
    session: int = 0
    desired: tuple = ()
    tokens: tuple = ()
    protocol_generation: int = 0
    topology_generation: int = 0
    sample_time: float | None = None

    @property
    def membership_locked(self):
        # This is a preflight decision, not proof of atomic admission.
        return True


class MembershipPolicy:
    """Require exact native and hub proof, even if every menu says Arcade."""
    def __init__(self, staging, *, native_preflight=_check_used):
        if not callable(native_preflight):
            raise ValueError('native drain preflight required')
        self.staging = staging
        self.native_preflight = native_preflight

    def check(self, endpoints, *, operator_confirmed=False):
        staging, hub = self.staging, self.staging.hub
        def deny(reason):
            return MembershipDecision(False, reason)
        if operator_confirmed is not True:
            return deny('explicit operator-confirmed native boundary required')
        if hub.closed or hub.cleanup_failed or hub._session_cleanup_uncertain or hub._reset_requested.is_set():
            return deny('hub reset, shutdown or cleanup uncertainty')
        staging.reap()
        if staging.active is None:
            return deny('no active GT3 cohort')
        sid, driver = staging.active
        if driver.state != 'resident' or driver.cohort.state != 'resident':
            return deny('resident cohort required')
        selected = staging.admission._selected()
        if selected is None or selected.selected.identity != IDENTITY:
            return deny('exact selected GT3 protocol required')
        try:
            desired = tuple(normalize_endpoint(n) for n in endpoints)
        except (TypeError, ValueError):
            return deny('invalid target endpoint')
        if (not 2 <= len(desired) <= selected.selected.nodes or len(set(desired)) != len(desired)):
            return deny('distinct 2..capacity members required')
        snapshots = {s.endpoint: s for s in hub.snapshot()}
        session = hub._sessions.get(sid)
        if (session is None or session.driver is not driver
                or len(session.endpoints) != len(driver.nodes)):
            return deny('active lease does not own cohort')
        existing = tuple(session.endpoints)
        if (desired == existing or not set(desired).intersection(existing)
                or not set(desired).issubset(set(existing) | set(staging.stages))):
            return deny('changed cohort with retained members and staged additions required')
        # The live host's peer order must be exactly the lease order.
        if tuple(n.peer for n in driver.nodes) != tuple(hub._endpoints[n].client for n in existing):
            return deny('host and lease peer order differ')
        current_tokens = session.tokens
        for name, token, node in zip(existing, current_tokens, driver.nodes):
            s = snapshots[name]
            if (s.session != sid or s.token != token or s.process is None
                    or token.connection_epoch is None or s.info != (IDENTITY, 1)
                    or s.protocol_relation != 'selected' or s.quarantined or s.discovery_issue
                    or not hub.lease_current(sid, token)):
                return deny('survivor lease, identity or emulator pause changed')
            if node.identity != s.process or node.process.poll() is not None:
                return deny('survivor process ownership changed')
            try:
                if node.peer.info() != (IDENTITY, 1):
                    return deny('survivor emulator pause changed')
            except Exception:
                return deny('survivor emulator pause unavailable')
        # A previously transitioned cohort must have acknowledged every status.
        transition = getattr(driver.cohort, '_lobby_transition', None)
        if transition is not None and not transition.acknowledged:
            return deny('previous native topology acknowledgement pending')
        status = driver.status
        if not isinstance(status, dict) or not isinstance(status.get('traffic'), dict):
            return deny('native status unavailable')
        snapshot = staging.menu_snapshot(sid)
        if snapshot.observation is None or snapshot.sampled_at is None:
            return deny('fresh repeated Arcade or native link-arming observations required')
        observation = snapshot.observation
        arcade = snapshot.stable_samples >= 2 and observation.menu.all_arcade
        link_arming = (snapshot.stable_link_arming >= 2
                       and observation.menu.phase == 'transition'
                       and observation.transport.phase == 'control-only')
        if not (arcade or link_arming) or observation.transport.phase == 'unknown':
            return deny('fresh repeated Arcade or native link-arming observations required')
        if observation.transport.frame_history:
            return deny('post-PFIS membership migration not qualified')
        if (observation.transport.generation != status['traffic'].get('topology_generation')
                or status.get('stage') != 'active'
                or len(status['traffic'].get('peers', ())) != len(existing)):
            return deny('native status/topology observation mismatch')
        added = tuple(n for n in desired if n not in existing)
        for name in added:
            sid2, stage = staging.stages[name]
            s = snapshots.get(name)
            if (stage.state != 'staged' or stage.node is None or s is None or s.session != sid2
                    or s.info != (IDENTITY, 1) or s.protocol_relation != 'selected'
                    or s.process is None or s.token.connection_epoch is None or s.quarantined
                    or not hub.lease_current(sid2, s.token)
                    or s.process != stage.node.identity or stage.node.process.poll() is not None):
                return deny('fresh staged addition lease invalid')
            try:
                stage.node.verify_staged()
            except Exception:
                return deny('fresh staged addition preflight failed')
        try:
            # Recheck the original guest's complete control-only host state.
            # _check_used performs read-only native mailbox/topology inspection.
            proof = self.native_preflight(driver.cohort)
            if proof is None:
                raise RuntimeError('no native drain proof')
        except Exception:
            return deny('native control session drain unconfirmed')
        # A successful proof does not authorize an automatic write. Runtime
        # commit requires its own atomic ownership and pause revalidation.
        return MembershipDecision(True, 'control-only native preflight satisfied', sid, desired,
                                  current_tokens + tuple(snapshots[n].token for n in added),
                                  selected.generation, observation.transport.generation,
                                  snapshot.sampled_at)
