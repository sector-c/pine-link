"""GT3-specific Popen-style adapter for a retained, owned Windows Job Object.

Never attaches to a PID. A process that exited naturally is still subject to
Job Object disposal because child processes may remain alive. The cohort
retains locks and Job handles if any cleanup is unconfirmed.
"""
from subprocess import TimeoutExpired
from .windows_cohort import CabinetProcess


class OwnedGt3Process:
    def __init__(self, cohort, cabinet, *, stop_timeout=5):
        if (type(cabinet) is not CabinetProcess or
                not cohort.validates_cabinet(str(cabinet.port), cabinet)):
            raise ValueError('current explicitly owned GT3 Windows cabinet required')
        if type(stop_timeout) not in (int, float) or not 0 < stop_timeout <= 30:
            raise ValueError('bounded GT3 Windows Job disposal required')
        self._cohort, self._cabinet, self._timeout = cohort, cabinet, stop_timeout
        self.pid, self.identity, self.port = cabinet.pid, cabinet.identity, cabinet.port

    @property
    def requires_owner_disposal(self):
        """A terminated root is not evidence that its complete Job has exited."""
        return self._cabinet._disposed_code is None

    def poll(self):
        return self._cabinet.poll()

    def terminate(self):
        if self.requires_owner_disposal:
            self._cohort.dispose_member(self._cabinet, timeout=self._timeout)

    def kill(self):
        self.terminate()

    def wait(self, timeout=None):
        code = self.poll()
        if code is None or self.requires_owner_disposal:
            raise TimeoutExpired(f'owned GT3 job {self.port}', timeout)
        return code
