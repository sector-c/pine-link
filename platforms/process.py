from dataclasses import dataclass
import subprocess

@dataclass(frozen=True)
class ProcessIdentity:
    pid: int
    start_ticks: int
    boot_id: str


def stop_owned_processes(processes, timeout=5):
    """Dispose explicitly owned child handles, never arbitrary PIDs or trees.

    Request termination of every child before waiting; escalate individually.
    Raise if any child cannot be confirmed exited. Callers must retain their leases.
    """
    processes = tuple(processes)
    errors = []
    for process in processes:
        try:
            if process.poll() is None:
                process.terminate()
        except (OSError, subprocess.SubprocessError) as exc:
            errors.append(str(exc))
    for process in processes:
        try:
            if process.poll() is None:
                try:
                    process.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            errors.append(str(exc))
    if any(process.poll() is None for process in processes):
        raise RuntimeError('owned process still running: ' + '; '.join(errors))
    return [process.returncode for process in processes]
