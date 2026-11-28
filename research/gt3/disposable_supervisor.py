"""Fail-closed process-lifetime supervisor for disposable GT3 native-code trials.

The GT3 adapter is kept resident for the *entire emulator process lifetime*.
Stock PINE cannot prove JIT cache coherency or absence of EE return addresses,
so it is NEVER legal to free the executable arena while any guest remains.
A host may close only after EVERY managed Popen-style emulator has exited.

The supervisor does not install game hooks, access original media, or
automatically recover a poisoned/partially written session. Do not attach
to unrelated processes. It owns only processes created by the test runner.
"""
from enum import Enum
import subprocess


class SupervisorFault(RuntimeError):
    pass


class State(str, Enum):
    MANAGED = 'managed'
    DISPOSING = 'disposing'
    CLOSED = 'closed'
    FAULTED = 'faulted'


class DisposableGt3Supervisor:
    def __init__(self, host, processes, *, stop_timeout=5, release_transport=None):
        self.processes = tuple(processes)
        if len(self.processes) < 2 or len({id(p) for p in self.processes}) != len(self.processes):
            raise ValueError('two or more independently managed PCSX2 handles required')
        if any(not all(callable(getattr(p, name, None)) for name in
                       ('poll','terminate','wait','kill')) for p in self.processes):
            raise ValueError('each emulator must expose process lifecycle operations')
        if not 0 < stop_timeout <= 30:
            raise ValueError('invalid bounded stop timeout')
        if not callable(getattr(host, 'close_after_guest_disposal', None)) and not callable(
                getattr(host,'close_after_all_guest_processes_exit', None)):
            raise ValueError('host lacks verified disposal-only close operation')
        if release_transport is not None and not callable(release_transport):
            raise ValueError('disposal-only transport release callback required')
        self.release_transport = release_transport
        self.host = host
        self.timeout = stop_timeout
        self.state = State.MANAGED

    def check(self):
        if self.state != State.MANAGED:
            raise SupervisorFault('session no longer managed and active')
        if any(p.poll() is not None for p in self.processes):
            self.state = State.FAULTED
            raise SupervisorFault('an instrumented emulator exited unexpectedly: dispose peers')
        if getattr(self.host, 'faulted', False):
            self.state = State.FAULTED
            raise SupervisorFault('persistent native host faulted: dispose all guests')
        if getattr(getattr(self.host, 'state', None), 'value', '') == 'faulted':
            self.state = State.FAULTED
            raise SupervisorFault('persistent native host faulted: dispose all guests')
        if getattr(getattr(self.host, 'stage', None), 'value', '') == 'faulted':
            self.state = State.FAULTED
            raise SupervisorFault('persistent native host faulted: dispose all guests')

    def dispose(self):
        if self.state == State.CLOSED:
            raise SupervisorFault('already closed')
        self.state = State.DISPOSING
        try:
            for p in self.processes:
                if p.poll() is None:
                    p.terminate()
            # PCSX2 Linux can block joining its PINE server if the accepted
            # client socket remains open. Release only after all owned VMs
            # have been asked to terminate. Keep leases and resident arena
            # ownership until all processes actually exit. Never resume/poll.
            transport_error = None
            if self.release_transport is not None:
                try:
                    self.release_transport()
                except Exception as exc:
                    transport_error = type(exc).__name__
            escalated = []
            for slot, p in enumerate(self.processes):
                if p.poll() is None:
                    try:
                        p.wait(timeout=self.timeout)
                    except (TimeoutError, subprocess.TimeoutExpired):
                        escalated.append(slot)
                        p.kill()
                        p.wait(timeout=self.timeout)
            if any(p.poll() is None for p in self.processes):
                raise SupervisorFault('live instrumented PCSX2 remains: cannot detach host')
            if callable(getattr(self.host,'close_after_all_guest_processes_exit',None)):
                self.host.close_after_all_guest_processes_exit(verified_all_exited=True)
            else:
                self.host.close_after_guest_disposal(all_guest_processes_exited=True)
        except BaseException:
            self.state = State.FAULTED
            raise
        self.state = State.CLOSED
        return {'all_guest_processes_exited':True,
                'host_detached_after_disposal':True,
                'native_arena_hot_free_performed':False,
                'exit_codes':tuple(p.poll() for p in self.processes),
                'forced_slots':tuple(escalated),
                'transport_release_error':transport_error}
