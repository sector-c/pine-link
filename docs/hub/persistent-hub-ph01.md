# PH-01 — Persistent hub foundation

Opt-in discovery-only alpha. Existing zero-argument, positional, arcade, GT3 managed and LAN CLI behavior remains unchanged. This is not automatic game admission or native topology hot-plug.

## Run

```sh
python pine_link.py --hub 28011 28012 28013 28014 28015 28016 28017 28018
```

Numeric endpoints are localhost TCP only. Linux PCSX2 typically exposes Unix sockets; supply explicit paths instead. With no endpoint arguments this new mode monitors the historical two numeric defaults, 28011 and 28012. Stop other PINE clients before running it; do not run it alongside an existing relay on the same endpoints. Stop with Ctrl+C or SIGTERM. Optional `--seconds` and `--scan-interval` bound the discovery run and polling delay (not a hard deadline for a blocking IPC exchange).

## Implementation

- `hub.manager.HubManager` owns up to eight configured clients and runs with zero connected or even zero configured endpoints.
- Immutable endpoint snapshots and a bounded event queue expose discovery changes, session start/end/fault and cleanup failures.
- Explicit session leases reserve disjoint endpoints for trusted drivers. The driver implements bounded `poll(clients) -> bool` and `close(clients) -> None`. A driver must verify compatibility before writes and confirm cleanup or raise. The hub skips leased clients during discovery. After successful cleanup, endpoints return to fresh discovery. Failed cleanup quarantines the affected endpoints for the remainder of that hub lifetime.
- Single owner thread; no parallel probes, GUI threads or writable engine migration yet. An observed discovery generation is not a verified emulator process identity; PH-03 must establish that before automatic writable admission.
- Shutdown closes active drivers and endpoint clients, reporting cleanup errors with a nonzero exit status. No claim of safe native guest unpatching is made by the generic framework.

## Evidence

Seven focused local Python 3.13.5 tests passed against the new hub files and the exact existing PINE client blob. This includes a real localhost TCP metadata stub: offline, detected GT3 identity, then offline again in the same hub. Other tests cover repeated arrivals, exclusive session leases, independent discovery, failed cleanup quarantine, shutdown and invalid configurations. Direct module smoke tests with zero connected endpoints and SIGTERM exited 0. These are not live PCSX2 tests, integrated-main regression or proof of dynamic GT3 membership.

PH-02 will add configurable endpoint slots, platform socket discovery and backoff. PH-03 and later phases own stable process identity, protocol matching, admission and native topology changes. Existing engines are intentionally not migrated in PH-01.

**PH-02 update:** The old two-default description above is historical. The opt-in hub now uses eight configured defaults, directory-based Unix socket discovery, backoff and metadata matching. See [PH-02](persistent-hub-ph02.md).
