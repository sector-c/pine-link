"""Experimental owned Windows launch lifecycle, without game relay admission.

Caller must provide disposable, independently initialized profiles beneath a
trusted parent. Native and effective emulator profile isolation are separate
qualification gates. This module never writes to emulator memory.
"""
from .windows_launch import prepare_launches
from .windows_job import launch_owned_job
from .windows_native import lock_profile
from .windows_peer import observe_peer
from .transport import connect_tcp
from .windows_profile import inspect_dacl, _native, _user_sid


class CleanupUnconfirmed(RuntimeError):
    """An owned resource must not be released or replaced yet."""


def check_private_profile(path):
    """Check the root ACL; not a substitute for parent or asset qualification."""
    sid = _user_sid(*_native())
    protected, entries = inspect_dacl(path)
    if (not protected or {e[0] for e in entries} != {sid, 'S-1-5-18'} or
            any(mask != 0x1f01ff or flags & 3 != 3 or flags & 0x18
                for _, mask, flags in entries)):
        raise ValueError('profile root does not have the expected protected private DACL')


class QualificationCohort:
    """Explicit owner of profile locks and launched jobs, with no attach API."""
    def __init__(self, executable, profiles_and_games, *, preflight=prepare_launches,
                 check_profile=check_private_profile, lock=lock_profile,
                 launch=launch_owned_job, connect=connect_tcp, observe=observe_peer):
        self.executable = executable
        self.pairs = tuple(profiles_and_games)
        self._preflight, self._check_profile = preflight, check_profile
        self._lock, self._launch = lock, launch
        self._connect, self._observe = connect, observe
        self._locks, self._jobs = {}, {}
        self.plans = ()
        self.state = 'new'

    def start(self):
        if self.state != 'new':
            raise RuntimeError('fresh qualification cohort required')
        self.state = 'starting'
        try:
            self.plans = self._preflight(self.executable, self.pairs)
            for plan in self.plans:
                self._check_profile(plan.profile)
                self._locks[plan.profile] = self._lock(plan.profile/'.pinelink-qualification.lock')
            # Reject configuration drift between planning and obtaining locks.
            if self._preflight(self.executable, self.pairs) != self.plans:
                raise RuntimeError('launch plan changed during lock acquisition')
            for plan in self.plans:
                self._check_profile(plan.profile)
                self._jobs[plan.port] = self._launch(plan.argv, cwd=plan.profile)
            self.state = 'running'
        except BaseException:
            self.close()
            raise

    def observe_ownership(self):
        """Check local TCP peer against owned root identity; no PINE commands."""
        if self.state != 'running':
            raise RuntimeError('running qualification cohort required')
        result = {}
        for port, job in self._jobs.items():
            identity = job.root_identity()
            if identity is None:
                raise RuntimeError('owned emulator root is no longer running')
            try:
                with self._connect(str(port)) as connection:
                    observed = self._observe(connection)
            except OSError:
                observed = None
            if observed is not None and observed != identity:
                raise RuntimeError('TCP endpoint belongs to a different process')
            if job.root_identity() != identity:
                raise RuntimeError('owned emulator root identity changed')
            result[port] = observed == identity
        return result

    def close(self):
        """Try all jobs before releasing any lock; retry uncertain cleanup."""
        if self.state == 'closed':
            return
        self.state = 'closing'
        errors = []
        for port, job in tuple(self._jobs.items()):
            try:
                job.close()
            except Exception as exc:
                errors.append(f'port {port}: {exc}')
            else:
                del self._jobs[port]
        if self._jobs:
            self.state = 'uncertain'
            raise CleanupUnconfirmed('; '.join(errors))
        for path, lock in tuple(self._locks.items()):
            try:
                lock.close()
            except Exception as exc:
                errors.append(f'profile {path}: {exc}')
            else:
                del self._locks[path]
        if self._locks:
            self.state = 'uncertain'
            raise CleanupUnconfirmed('; '.join(errors))
        self.state = 'closed'
