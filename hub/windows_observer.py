"""Read-only persistent hub for explicitly owned Windows cabinet groups."""
from pathlib import Path

from protocol_registry import scan
from platforms.windows_cohort import CohortWindowsBackend
from .console import WindowsKeys
from .manager import HubManager


def run_owned_hub(cohort, shutdown, *, notify=print, keys=None, hub_factory=HubManager,
                  backend_factory=CohortWindowsBackend, interval=.5):
    """Keep the same hub and stable logical slots across explicit job restarts.

    Only exited cabinets may be restarted here. There is no writable admission,
    automatic game patching, profile recreation or external process adoption.
    """
    if cohort.state != 'running':
        raise RuntimeError('running owned cohort required')
    ports = tuple(plan.port for plan in cohort.plans)
    backend = backend_factory(cohort, strict_discovery=True)
    if getattr(backend, 'observation_only', False) is not True:
        raise RuntimeError('owned observation hub requires read-only backend')
    root = Path(__file__).resolve().parents[1] / 'protocols'
    keys = WindowsKeys() if keys is None else keys
    hub = hub_factory(tuple(str(p) for p in ports), backend=backend,
                      registry_provider=lambda: scan(root), interval=interval,
                      retry_initial=.2, retry_max=2)
    try:
        notify('Persistent owned observation hub. R resets protocol; 1-8 restart exited slots; Q quits.')
        while not shutdown.is_set():
            hub.tick()
            for event in hub.drain_events():
                notify(f'{event.kind.upper()} {event.endpoint} {event.detail}')
            commands = keys.poll()
            if 'q' in commands or shutdown.is_set():
                shutdown.set()
                break
            if 'r' in commands:
                hub.reset_protocol()
            for key in dict.fromkeys(commands):
                if key not in '12345678' or len(key) != 1:
                    continue
                i = int(key) - 1
                if i >= len(ports):
                    continue
                port = ports[i]
                node = hub.snapshot()[i]
                if (node.info is not None or node.session or node.quarantined
                        or hub.cleanup_failed or hub.protocol_snapshot().blocked):
                    notify(f'Slot {i+1}: restart refused until safe offline state')
                    continue
                status = cohort.instance_status().get(port)
                if status is None or status[0] not in ('exited', 'stopped'):
                    notify(f'Slot {i+1}: restart requires exited/stopped owned cabinet')
                    continue
                cohort.restart_instance(port, session_detached=True)
                notify(f'Slot {i+1}: relaunched; awaiting fresh generation')
            shutdown.wait(interval)
    finally:
        hub.close()
    if hub.cleanup_failed:
        raise RuntimeError('hub cleanup unconfirmed')
