"""PH-06.03 read-only linked-race, results and same-cohort return evidence.

A PFIS counter cannot prove that a car finished (it advances on the grid).
An ar/top or course selection page after PFIS cannot prove race completion
(the players may have cancelled). This tracker explicitly retains that
uncertainty. Nothing here authorizes native rebind or automatic game input.

GT3's ResultLinkBattle (decomp T191) has distinct first-goal, result-board,
and RACE_EVENT_END signals; the memory source is not yet live-qualified.
Optional independent results records are diagnostic-only until that source
has its own runtime address/object-lifetime verification.
"""
from dataclasses import dataclass
import math

from .gt3_menu import IDENTITY


@dataclass(frozen=True)
class LinkedResultEvidence:
    """Candidate observation from a separately implemented read-only sampler."""
    identity: tuple
    consistent: bool
    class_name: str
    object_address: int
    first_goal: bool
    board_done: bool
    end_event: bool


@dataclass(frozen=True)
class RaceCycleStatus:
    state: str = 'not-observed'
    reason: str = 'no native race evidence'
    frame_history: bool = False
    result_candidate: bool = False
    completed_verified: bool = False
    same_cohort_return: bool = False
    return_samples: int = 0
    session_generation: int | None = None

    @property
    def membership_locked(self):
        return True


class RaceCycleTracker:
    """Monotone frame history; bounded return evidence scoped to one cohort."""
    def __init__(self):
        self._generation = None
        self._frame_seen = False
        self._peer_count = None
        self._return_blocked = False
        self._results_candidate = False
        self._last_key = None
        self._last_sample_at = None
        self._last_frames = None
        self._host_frames = None
        self._host_completions = None
        self._return_count = 0
        self.status = RaceCycleStatus()

    def invalidate(self, reason):
        self._last_key = None
        # Keep the timestamp and counter high-water marks: invalid evidence
        # cannot make a cached observation fresh again.
        self._results_candidate = False
        self._return_count = 0
        self.status = RaceCycleStatus('unknown', reason, self._frame_seen,
                                      self._results_candidate, False, False,
                                      0, self._generation)
        return self.status

    def update(self, menu_snapshot, host_status, *, result_rows=None):
        observation = getattr(menu_snapshot, 'observation', None)
        try:
            traffic = host_status['traffic']
            generation = traffic['topology_generation']
            peers = tuple(traffic['peers'])
            ready = tuple(host_status['native_workers_ready'])
            if (host_status['stage'] != 'active' or type(generation) is not int
                    or generation < 0 or len(peers) < 2 or len(peers) > 8 or len(ready) != len(peers)
                    or any(v is not True for v in ready)):
                raise ValueError('incomplete native cohort evidence')
            frames = tuple(p['pfis_requests'] for p in peers)
            completions = tuple(p['pfis_completions_published'] for p in peers)
            if (any(type(v) is not int or v < 0 for v in frames + completions)
                    or any(c > f for c, f in zip(completions, frames))
                    or any(type(p['peer']) is not int or p['peer'] != i
                           for i,p in enumerate(peers))
                    or any(type(p[k]) is not int or p[k] != 0 for p in peers for k in (
                        'pfis_failure_replies','pfis_future_replies','pfis_cancelled_replies'))):
                raise ValueError('invalid or failed frame traffic')
        except (KeyError, ValueError, TypeError, IndexError):
            return self.invalidate('missing, inconsistent or failed native evidence')
        if self._generation is None:
            self._generation = generation
            self._peer_count = len(peers)
        if generation != self._generation or len(peers) != self._peer_count:
            # Before PFIS, topology can legitimately be established. After
            # PFIS, this tracker can never attest a return of the old cohort.
            self._return_blocked |= self._frame_seen
            self._generation = generation
            self._peer_count = len(peers)
            self._last_frames = None
            self._host_frames, self._host_completions = frames, completions
            self._frame_seen |= any(frames)
            return self.invalidate('topology changed; same-cohort return unqualified')
        self._frame_seen |= any(frames)
        if self._return_blocked:
            return self.invalidate('post-frame cohort continuity lost; return unqualified')
        if self._host_frames is not None and (
                any(a < b for a, b in zip(frames, self._host_frames)) or
                any(a < b for a, b in zip(completions, self._host_completions))):
            self._return_blocked |= self._frame_seen
            return self.invalidate('frame counters regressed; return unqualified')
        # Host continuity must survive an unavailable or stale menu sampler.
        self._host_frames, self._host_completions = frames, completions
        try:
            if (observation is None
                    or type(getattr(menu_snapshot, 'sampled_at', None)) not in (int, float)
                    or not math.isfinite(menu_snapshot.sampled_at)
                    or observation.transport.generation != generation
                    or observation.transport.phase == 'unknown'
                    or observation.menu.phase == 'unknown'
                    or len(observation.menu.peers) != len(peers)):
                raise ValueError('incomplete menu evidence')
        except (AttributeError, ValueError, TypeError, OverflowError):
            return self.invalidate('missing or inconsistent menu evidence')
        self._frame_seen |= observation.transport.frame_history
        stamp = menu_snapshot.sampled_at
        if self._last_sample_at is not None and stamp < self._last_sample_at:
            return self.invalidate('menu sample timestamp regressed')
        if self._last_key is not None and frames != self._last_frames:
            # A result candidate from a previous menu return cannot be
            # attributed to a later race in the same fixed cohort.
            self._results_candidate = False
        if frames != completions and (observation.menu.phase == 'arcade-candidate' or
                (all(p in ('waiting', 'course-selection') for p in observation.menu.peers)
                 and 'course-selection' in observation.menu.peers)):
            # A quiet request count does not mean the frame exchange drained.
            # Discard cached menu return evidence until fresh samples agree.
            self._last_sample_at = stamp
            self._last_frames = frames
            return self.invalidate('PFIS completions still outstanding')
        if self._last_sample_at is not None and stamp == self._last_sample_at:
            if frames != self._last_frames:
                # New frame traffic with a cached menu cannot be a return.
                self._last_key = None
                self._return_count = 0
                self._last_frames = frames
                self.status = RaceCycleStatus('frame-history', 'frame traffic changed under cached menu',
                                              self._frame_seen, self._results_candidate,
                                              False, False, 0, generation)
            return self.status
        self._last_sample_at, self._last_frames = stamp, frames
        if not self._frame_seen:
            self._last_key = None
            self._return_count = 0
            self.status = RaceCycleStatus('pre-frame', 'no PFIS history', False,
                                          False, False, False, 0, generation)
            return self.status
        # A fake or unqualified result-board signal must never be used to
        # grant membership. This only upgrades diagnostic confidence.
        if result_rows is not None:
            try:
                result_rows = tuple(result_rows)
                candidate = (len(result_rows) == len(peers) and all(
                    isinstance(v, LinkedResultEvidence) and
                    tuple(v.identity) == IDENTITY and v.consistent is True and
                    v.class_name == 'ResultLinkBattle' and
                    type(v.object_address) is int and v.object_address != 0 and
                    type(v.first_goal) is bool and type(v.board_done) is bool and
                    type(v.end_event) is bool and v.first_goal and v.board_done
                    and v.end_event for v in result_rows))
                self._results_candidate |= candidate
            except (TypeError, ValueError):
                pass
        page = observation.menu
        # These are the menu combinations observed after an intentional
        # race EXIT. They are NOT a proof of finishing the race.
        normal_arcade = page.phase == 'arcade-candidate'
        post_race_course = (all(p in ('waiting','course-selection') for p in page.peers)
                            and 'course-selection' in page.peers)
        returned = normal_arcade or post_race_course
        key = (generation, frames, tuple(page.peers),
               'arcade' if normal_arcade else 'course' if post_race_course else None)
        if returned and self._last_key == key:
            self._return_count += 1
        else:
            self._return_count = 1 if returned else 0
        self._last_key = key if returned else None
        candidate = self._return_count >= 2
        if returned:
            state = ('post-result-menu-candidate' if self._results_candidate
                     else 'post-frame-menu-return')
            reason = ('independent result candidate and stable menu return' if self._results_candidate
                      else 'menu returned after frame history; finish vs cancel unknown')
        elif self._results_candidate:
            state, reason = 'result-end-candidate', 'separate ResultLinkBattle signals; live provenance unqualified'
        else:
            state = 'frame-exchange' if observation.transport.phase == 'frame-exchange' else 'frame-history'
            reason = 'PFIS observed, no independent results evidence'
        self.status = RaceCycleStatus(state, reason, True, self._results_candidate,
                                      False, candidate, self._return_count, generation)
        return self.status
