# WIN-03: Windows process generation and ownership evidence

WIN-03 builds on WIN-02 without changing game engines, fingerprinting, Linux
`/proc` discovery, relay authorization or the global Windows capability flags.

## Native process identity

`platforms/windows_native.py` uses the minimal
`PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE` access mask. The original
process handle is checked with `GetProcessId`, `GetProcessTimes`, and
`WaitForSingleObject` before accepting a live PID plus creation `FILETIME`
identity. FILETIME is a 64-bit absolute count of 100-nanosecond intervals.
An exited process is not reported as live.

`platforms/windows_process.py` exposes `open_process_watch(pid, expected=...)`.
It holds a non-inheritable query-only process handle, compares the generation
before accepting an expected identity, and can report `running`, `exited`,
`replaced`, `unverified` and `closed`. Handle cleanup is explicit and
idempotent. Closing a watcher never terminates the process. External watchers
are *always* observation-only.

## Ownership and hub

Windows has no Linux `SO_PEERCRED` equivalent for these TCP endpoints.
The default `WindowsBackend.peer_pid` therefore remains `None`.
`QualificationCohort.classify_peer(connection)` compares a read-only,
double-checked IPv4 loopback TCP observation to the *original* process
handle from a private, fresh Job Object. It returns `owned`, `external`
or `unverified`. A foreign endpoint never gains the owner's PID.

`CohortWindowsBackend(cohort)` is an **explicit opt-in adapter** for read-only
hub observation. Supply it both to the transport clients and `HubManager`:
`backend = CohortWindowsBackend(cohort)`. Its `peer_pid` returns only a
reconfirmed owned root PID. `HubManager` records `NodeToken.process_owned`
and `EndpointState.process_owned`, bumps generation on an ownership change,
and checks ownership again before a session can poll. Missing or changed
evidence invalidates the lease. Linux's existing process and transport
verification logic is unchanged.

This adapter does **not** enable managed Windows launch, peer-identity,
private-file permission, Cobra or GT3 writable admission capability flags.
TCP observations are snapshots, not durable peer credentials. Existing
`windows_peer` and `windows_cohort` code must still undergo real Windows
and emulator qualification before a production attach path is enabled.

## Verification and remaining work

Cross-platform unit tests cover process exit/replacement, PID reuse,
handle cleanup, two simultaneous processes, owned/external classification,
hub token invalidation, and stopping a leased driver before polling after
ownership loss. The pre-existing native WIN-02 suite covers two independent
Job Object listeners and controlled process-tree cleanup.

Run locally from the repository root:

```sh
python -m unittest tests.test_win03_process_watch tests.test_win03_hub_ownership -v
python -m unittest tests.test_windows_native tests.test_windows_cohort tests.test_windows_job tests.test_hub_lifecycle tests.test_platform_backend -v
python -m unittest discover -v
```

On Windows, additionally qualify the native synthetic cohort and both-emulator
lifecycle (spawn, PINE port selection, replacement, teardown, profile isolation).
No Windows or emulator run is claimed from Linux-only development.

References:
- [GetProcessTimes](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocesstimes)
- [GetProcessId](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocessid)
- [Process access rights](https://learn.microsoft.com/en-us/windows/win32/procthread/process-security-and-access-rights)

## Continuity and cleanup follow-up

The opt-in cohort adapter now exposes the complete observed process generation
and endpoint-specific ownership together, through `Pine.connection_process_snapshot`.
The hub never converts this evidence to a PID and opens a different process to
recover a generation. External process generations are observable but are not
owned, even if an identity belongs to another port in the same cohort. The
qualification adapter cannot start hub sessions; this deliberately does not
promote TCP snapshots to production managed admission. Legacy Linux transport
snapshots and game drivers retain their existing interfaces.

A failed `CloseHandle` is reported rather than silently accepting a one-shot
identity. Retained watchers preserve their handle for explicit cleanup retry;
exit during a PID lookup is rechecked against the original handle. A failed
one-shot close is an error, not evidence that cleanup was confirmed.

Linux qualification of the uploaded branch snapshot (`cf1ac9d`): 612 tests,
604 passed, 8 native Windows tests skipped. After this follow-up: 621 tests,
613 passed, 8 skipped (Python 3.13.5). Nine new tests cover handle failure and
retry, exit during lookup, full-generation snapshots, port-specific ownership,
read-only admission rejection and independent hub lease containment. The
native two-job test now closes one root while verifying that the other remains
owned and both profile locks stay held until cohort cleanup.

Run the additional regression suite with:

```sh
python -m unittest tests.test_win03_continuity -v
python -m unittest discover -v
```

Actual simultaneous Windows emulator processes and the native Job Object
lifecycle remain unqualified until run on Windows. GitHub Actions was not
modified or enabled.
