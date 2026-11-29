"""Experimental owned Windows launch lifecycle, without game relay admission.

Caller must provide disposable, independently initialized profiles beneath a
trusted parent. Native and effective emulator profile isolation are separate
qualification gates. This module never writes to emulator memory.
"""
from dataclasses import replace
import math
from pathlib import Path
import time
from .windows_launch import prepare_launches, set_disposable_port
from .windows_job import launch_owned_job
from .windows_native import lock_profile
from .windows_peer import observe_peer
from .windows_ports import discover_listener, PortReservations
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


class CabinetProcess:
    """Generation-bound view of one existing owned job, not a PID attach API."""
    def __init__(self, cohort, port, job, identity):
        self._cohort, self.port, self._job = cohort, port, job
        self.identity, self.pid = identity, identity.pid
        self._disposed_code = None

    def poll(self):
        if self._disposed_code is not None:
            return self._disposed_code
        if self._cohort._jobs.get(self.port) is not self._job:
            raise RuntimeError('cabinet job generation no longer current')
        return self._job.root_exit_code()


class QualificationCohort:
    """Explicit owner of profile locks and launched jobs, with no attach API."""
    def __init__(self, executable, profiles_and_games, *, preflight=prepare_launches,
                 check_profile=check_private_profile, lock=lock_profile,
                 launch=launch_owned_job, connect=connect_tcp, observe=observe_peer,
                 automatic_ports=False, reserve=PortReservations, configure_port=set_disposable_port,
                 instance_env=None, clock=time.monotonic, sleep=time.sleep):
        self.executable = executable
        self.pairs = tuple(profiles_and_games)
        self._preflight, self._check_profile = preflight, check_profile
        self._lock, self._launch = lock, launch
        self._connect, self._observe = connect, observe
        self._automatic_ports = automatic_ports
        self._reserve, self._configure_port = reserve, configure_port
        self._locks, self._jobs = {}, {}
        self._blocked = set()
        self._instance_env = {Path(path): dict(env) for path, env in (instance_env or {}).items()}
        self._clock, self._sleep = clock, sleep
        self.plans = ()
        self.state = 'new'

    def _plan(self, *, allocated=False):
        if self._automatic_ports and not allocated:
            return self._preflight(self.executable, self.pairs, automatic_ports=True)
        return self._preflight(self.executable, self.pairs)

    def _start_job(self, plan):
        env = self._instance_env.get(plan.profile)
        if env is None:
            return self._launch(plan.argv, cwd=plan.profile)
        return self._launch(plan.argv, cwd=plan.profile, env=dict(env))

    def start(self):
        if self.state != 'new':
            raise RuntimeError('fresh qualification cohort required')
        self.state = 'starting'
        try:
            self.plans = self._plan()
            if not set(self._instance_env) <= {plan.profile for plan in self.plans}:
                raise ValueError('environment overrides must name an explicit profile')
            for plan in self.plans:
                self._check_profile(plan.profile)
                self._locks[plan.profile] = self._lock(plan.profile/'.pinelink-qualification.lock')
            # Reject configuration drift between planning and obtaining locks.
            if self._plan() != self.plans:
                raise RuntimeError('launch plan changed during lock acquisition')
            if self._automatic_ports:
                with self._reserve(len(self.plans)) as reservations:
                    assigned = tuple(replace(plan, port=port)
                                     for plan, port in zip(self.plans, reservations.ports, strict=True))
                    for old, new in zip(self.plans, assigned):
                        self._check_profile(old.profile)
                        self._configure_port(old, new.port)
                    if self._plan(allocated=True) != assigned:
                        raise RuntimeError('allocated launch plan changed')
                    self.plans = assigned
                    for plan in self.plans:
                        self._check_profile(plan.profile)
                        reservations.release(plan.port)
                        self._jobs[plan.port] = self._start_job(plan)
            else:
                for plan in self.plans:
                    self._check_profile(plan.profile)
                    self._jobs[plan.port] = self._start_job(plan)
            self.state = 'running'
        except BaseException:
            self.close()
            raise

    def discover_owned_listener(self, port, *, discover=discover_listener):
        """Check an explicitly launched root against its configured listener."""
        if self.state != 'running' or port not in self._jobs or port in self._blocked:
            return None
        job = self._jobs[port]
        identity = job.root_identity()
        if identity is None or discover(port, expected=identity) != identity:
            return None
        return identity if job.root_identity() == identity else None

    def observe_ownership(self):
        """Check local TCP peer against owned root identity; no PINE commands."""
        if self.state != 'running':
            raise RuntimeError('running qualification cohort required')
        result = {}
        for port, job in self._jobs.items():
            if port in self._blocked:
                result[port] = False
                continue
            identity = job.root_identity()
            if identity is None:
                raise RuntimeError('owned emulator root is no longer running')
            if self._automatic_ports and self.discover_owned_listener(port) != identity:
                result[port] = False
                continue
            try:
                with self._connect(str(port)) as connection:
                    observed = self._observe(connection)
            except OSError:
                observed = None
            if observed is not None and observed != identity:
                raise RuntimeError('TCP endpoint belongs to a different process')
            if job.root_identity() != identity:
                raise RuntimeError('owned emulator root identity changed')
            result[port] = observed == identity and (not self._automatic_ports or
                                                    self.discover_owned_listener(port) == identity)
        return result

    def instance_status(self):
        """Read root exit status without adopting a new process or auto-restarting."""
        result = {}
        for plan in self.plans:
            port = plan.port
            if port in self._blocked:
                result[port] = ('cleanup-unconfirmed', None)
            elif port not in self._jobs:
                result[port] = ('stopped', None)
            else:
                code = self._jobs[port].root_exit_code()
                result[port] = ('running', None) if code is None else ('exited', code)
        return result

    def wait_ready(self, port, *, timeout=30):
        """Require live owned listener AND connected peer; never send PINE commands."""
        if not math.isfinite(timeout) or not 0 < timeout <= 300:
            raise ValueError('readiness timeout must be in (0, 300]')
        if self.state != 'running' or port not in self._jobs or port in self._blocked:
            raise RuntimeError('active owned instance required')
        job = self._jobs[port]
        deadline = self._clock() + timeout
        while True:
            identity = job.root_identity()
            if identity is None:
                raise RuntimeError('emulator exited or its identity is unavailable')
            if self.discover_owned_listener(port) == identity:
                try:
                    remaining = deadline - self._clock()
                    if remaining <= 0:
                        raise TimeoutError('owned emulator listener/peer readiness unconfirmed')
                    # Native TCP connections use the remaining deadline; injected test
                    # transports retain their existing single-argument contract.
                    connection = (self._connect(str(port), timeout=min(2, remaining))
                                  if self._connect is connect_tcp else self._connect(str(port)))
                    with connection as active_connection:
                        observed, classification = self.classify_peer(active_connection)
                        if observed is not None and classification != 'owned':
                            raise RuntimeError('TCP endpoint belongs to a different process')
                        if (classification == 'owned' and observed == identity and
                                self.discover_owned_listener(port) == identity and
                                self._clock() <= deadline):
                            return identity
                except OSError:
                    pass
            remaining = deadline - self._clock()
            if remaining <= 0:
                raise TimeoutError('owned emulator listener/peer readiness unconfirmed')
            self._sleep(min(.1, remaining))

    def cabinet_process(self, port):
        """Capture the original live job generation for explicit admission."""
        if self.state != 'running' or port in self._blocked or port not in self._jobs:
            raise RuntimeError('active owned cabinet required')
        job = self._jobs[port]
        identity = job.root_identity()
        if identity is None or job.root_exit_code() is not None:
            raise RuntimeError('live owned cabinet generation required')
        return CabinetProcess(self, port, job, identity)

    def validates_cabinet(self, endpoint, process):
        return (type(process) is CabinetProcess and process._cohort is self and
                str(process.port) == endpoint and self.state == 'running' and
                process.port not in self._blocked and
                self._jobs.get(process.port) is process._job and
                process._job.root_identity() == process.identity and
                process.poll() is None)

    def dispose_member(self, process, *, timeout):
        """Dispose one exact owned Windows job while retaining cohort profile leases.

        GT3's native adapter must remain resident until *every* job member
        has exited. A root PID exit is not sufficient. On uncertain cleanup,
        retain the blocked job/lock instead of authorizing a replacement.
        """
        p = process
        if (self.state != 'running' or type(p) is not CabinetProcess or
                p._cohort is not self or type(timeout) not in (int, float) or
                not math.isfinite(timeout) or not 0 < timeout <= 30):
            raise ValueError('current owned cabinet and bounded disposal required')
        if p._disposed_code is not None:
            return p._disposed_code
        if p.port in self._blocked or self._jobs.get(p.port) is not p._job:
            raise CleanupUnconfirmed('current owned cabinet generation unavailable')
        self._blocked.add(p.port)
        try:
            code = p._job.close(timeout=timeout, capture_exit=True)
            if type(code) is not int:
                raise RuntimeError('owned Windows GT3 root exit unconfirmed')
        except BaseException as exc:
            # Deliberately retain the job, lock, and blocked port. Retrying
            # with a replacement PID or releasing the native host is unsafe.
            raise CleanupUnconfirmed(f'port {p.port}: {exc}') from exc
        else:
            p._disposed_code = code
            del self._jobs[p.port]
            self._blocked.remove(p.port)
            return code

    def dispose_pair(self, processes, *, timeout):
        """Dispose exactly the captured pair, retaining persistent profile locks.

        Called by the owner after stopping relay work. Try both jobs even when
        one fails. A stale handle must never terminate a replacement job.
        """
        pair = tuple(processes)
        if (self.state != 'running' or len(pair) != 2 or
                any(type(p) is not CabinetProcess or p._cohort is not self for p in pair) or
                len({p.port for p in pair}) != 2 or
                any(p._disposed_code is None and self._jobs.get(p.port) is not p._job for p in pair)):
            raise ValueError('current owned cabinet pair required')
        errors = []
        for p in pair:
            if p._disposed_code is not None:
                continue
            self._blocked.add(p.port)
            try:
                code = p._job.close(timeout=timeout, capture_exit=True)
                if type(code) is not int:
                    raise RuntimeError('owned cabinet exit code unavailable')
            except Exception as exc:
                errors.append(f'port {p.port}: {exc}')
            else:
                p._disposed_code = code
                del self._jobs[p.port]
                self._blocked.remove(p.port)
        if errors:
            raise CleanupUnconfirmed('; '.join(errors))
        return [p._disposed_code for p in pair]

    def stop_instance(self, port, *, session_detached=False):
        """Caller must detach any relay; preserve profile lease for explicit relaunch."""
        if self.state != 'running' or not any(p.port == port for p in self.plans):
            raise RuntimeError('known running cohort required')
        if session_detached is not True:
            raise RuntimeError('explicit session detachment confirmation required')
        if port not in self._jobs:
            return
        self._blocked.add(port)
        try:
            self._jobs[port].close()
        except Exception as exc:
            raise CleanupUnconfirmed(f'port {port}: {exc}') from exc
        del self._jobs[port]
        self._blocked.remove(port)

    def restart_instance(self, port, *, session_detached=False):
        """Replace exactly one job after verified disposal, retaining all leases.

        No automatic guest reattachment. Caller must reverify the new generation.
        A failed launch leaves the instance stopped; explicit retry is permitted.
        """
        self.stop_instance(port, session_detached=session_detached)
        plan = next(p for p in self.plans if p.port == port)
        if self._plan(allocated=True) != self.plans:
            raise RuntimeError('launch plan changed before relaunch')
        self._check_profile(plan.profile)
        self._jobs[port] = self._start_job(plan)
        return self._jobs[port].pid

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
                self._blocked.discard(port)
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


    def classify_peer(self, connection):
        """Read-only: observed external / verified job-owned / unverified.

        Observe both TCP directions, then compare to the ORIGINAL owned job
        process handle twice. Never adopt a process from a PID or port alone.
        """
        if self.state != 'running':
            return None, 'unverified'
        try:
            remote = connection.getpeername()
            local = connection.getsockname()
            if (not isinstance(remote, tuple) or not isinstance(local, tuple) or
                    len(remote) < 2 or len(local) < 2 or remote[0] != '127.0.0.1' or
                    local[0] != '127.0.0.1' or
                    type(remote[1]) is not int):
                return None, 'unverified'
            job = self._jobs.get(remote[1]) if remote[1] not in self._blocked else None
            observed = self._observe(connection)
            if observed is None:
                return None, 'unverified'
            owned = job.root_identity() if job is not None else None
            if owned is not None and observed == owned and job.root_identity() == owned:
                return owned, 'owned'
            return observed, 'external'
        except (OSError, ValueError, RuntimeError):
            return None, 'unverified'

    def verified_peer_pid(self, connection):
        identity, ownership = self.classify_peer(connection)
        return identity.pid if ownership == 'owned' else None

    def owns_process(self, identity):
        if identity is None or self.state != 'running':
            return False
        # Ownership is checked against immutable creation-time handles only.
        return any(port not in self._blocked and job.root_identity() == identity
                   for port, job in self._jobs.items())


class CohortWindowsBackend:
    """Explicit read-only bridge between a fresh cohort and hub transport.

    Wrap WindowsBackend rather than relaxing its global peer-identity capability.
    Neither this adapter nor a confirmed TCP observation authorizes guest writes.
    """
    full_process_evidence = True
    observation_only = True

    def __init__(self, cohort, *, strict_discovery=False):
        from .windows import WindowsBackend
        self._base = WindowsBackend()
        self._cohort = cohort
        self._strict_discovery = strict_discovery
        self.requires_owned_evidence = strict_discovery
        self.capabilities = self._base.capabilities

    def resolve_endpoint(self, slot):
        target = self._base.resolve_endpoint(slot)
        if not self._strict_discovery:
            return target
        return target if self._cohort.discover_owned_listener(int(target.address)) else None

    def connect(self, endpoint):
        if not self._strict_discovery:
            return self._base.connect(endpoint)
        target = self.resolve_endpoint(endpoint)
        if target is None:
            raise RuntimeError('owned listener unavailable')
        connection = self._base.connect(target.address)
        try:
            identity, owned = self.peer_process_evidence(connection)
            if identity is None or not owned:
                raise RuntimeError('owned TCP connection unverified')
            return connection
        except BaseException:
            connection.close()
            raise

    def peer_pid(self, connection):
        if not self._strict_discovery:
            return self._cohort.verified_peer_pid(connection)
        identity, owned = self.peer_process_evidence(connection)
        return identity.pid if owned else None

    def peer_process_evidence(self, connection):
        """Return the full generation and port-bound ownership in one observation."""
        identity, classification = self._cohort.classify_peer(connection)
        if self._strict_discovery and classification == 'owned':
            try:
                port = connection.getpeername()[1]
                if self._cohort.discover_owned_listener(port) != identity:
                    return None, False
            except (OSError, ValueError, RuntimeError):
                return None, False
        return identity, classification == 'owned'

    def owns_process(self, identity):
        return self._cohort.owns_process(identity)

    def __getattr__(self, name):
        return getattr(self._base, name)


class CobraQualificationBackend(CohortWindowsBackend):
    """Narrow, opt-in development backend; never selected by get_backend()."""
    observation_only = False
    cobra_qualification_only = True

    def __init__(self, cohort, *, confirmed=False):
        if confirmed is not True or cohort.state != 'running':
            raise ValueError('explicit running Cobra qualification cohort required')
        if len(cohort.plans) != 2 or any(plan.data_root is None for plan in cohort.plans):
            raise ValueError('two stock Cobra cabinet launch plans required')
        super().__init__(cohort, strict_discovery=True)
