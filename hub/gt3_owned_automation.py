"""One-shot owned GT3 launch -> verified paused auto-stage -> cohort connect.

The operator explicitly approves disposable profiles in PiNE.GT3 (or passes
--auto-start --disposable). PINE can observe VM pause but cannot safely
pause a stock PCSX2 guest itself. This never adopts an external process,
changes guest memory outside the existing staged preflight, or retries a
failed native installation on the same VM generation.
"""
from dataclasses import dataclass

from platforms.process import stop_owned_processes


@dataclass(frozen=True)
class AutoCohortStatus:
    state: str = 'idle'
    detail: str = 'not armed'
    slots: tuple = ()


class OwnedGt3Automation:
    def __init__(self, launcher):
        self.launcher = launcher
        self.staging = launcher.staging
        self.status = AutoCohortStatus()
        self.indices = ()
        self.names = ()

    def start(self, indices):
        indices = tuple(indices)
        if self.status.state != 'idle' or self.staging.active is not None:
            raise RuntimeError('automatic GT3 cohort is single-use; start fresh VMs')
        if (not 2 <= len(indices) <= len(self.launcher.slots)
                or len(set(indices)) != len(indices)
                or any(type(i) is not int or not 0 <= i < len(self.launcher.slots)
                       for i in indices)):
            raise ValueError('automatic GT3 requires 2..8 distinct configured slots')
        if self.staging.stages or self.staging.auto_stage_status.state not in ('idle', 'cancelled'):
            raise RuntimeError('existing native stage/auto-watch cannot be adopted')
        if any(p.poll() is None for p in self.launcher.processes.values()):
            raise RuntimeError('automatic GT3 requires fresh owned emulator processes')
        self.indices = indices
        self.names = tuple(self.launcher.slots[i] for i in indices)
        self.status = AutoCohortStatus('launching', 'starting explicitly owned GT3 VMs', self.names)
        try:
            for i in indices:
                self.launcher.launch(i)
            self.staging.arm_auto_staging(self.names, operator_confirmed=True)
        except BaseException:
            self._fail('launch or staging authorization rejected')
            raise
        self.status = AutoCohortStatus('waiting-for-pause',
            'pause all initialized PCSX2 VMs before i.LINK; installation and connection are automatic',
            self.names)
        return self.status

    def poll(self):
        if self.status.state == 'connected' and self.staging.active is None:
            self.status = AutoCohortStatus('ended',
                'native cohort ended; a new attempt requires fresh owned emulators',
                self.names)
        if self.status.state != 'waiting-for-pause':
            return self.status
        if (any(i not in self.launcher.processes or
                self.launcher.processes[i].poll() is not None for i in self.indices)):
            self._fail('owned emulator exited before connection')
            return self.status
        watch = self.staging.auto_stage_status
        if watch.state in ('failed', 'expired', 'invalidated', 'cancelled'):
            self._fail('native stage watch ' + watch.state)
        elif watch.state == 'staged':
            try:
                # connect() revalidates every original native signature,
                # process identity, lease and paused worker generation.
                self.staging.connect(self.names)
            except BaseException:
                self._fail('native cohort handoff rejected')
                raise
            self.status = AutoCohortStatus('connected',
                'resident cohort connected; resume the owned VMs and enter i.LINK Battle',
                self.names)
        return self.status

    def _fail(self, reason):
        error = None
        try:
            self.staging.cancel_auto_staging()
            self.staging.stop()
        except BaseException as exc:
            error = exc
        finally:
            processes = tuple(self.launcher.processes[i] for i in self.indices
                              if i in self.launcher.processes)
            try:
                stop_owned_processes(processes)
            except BaseException as exc:
                error = exc
        self.status = AutoCohortStatus(
            'cleanup-failed' if error is not None else 'failed', reason, self.names)
        if error is not None:
            raise RuntimeError('GT3 automatic cohort cleanup unconfirmed') from error

    def cancel(self):
        if self.status.state == 'waiting-for-pause':
            self._fail('cancelled by operator')
        return self.status
