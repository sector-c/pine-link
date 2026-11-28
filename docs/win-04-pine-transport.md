# WIN-04: Windows PINE transport qualification

Baseline: main f1a3f8bd79ea1890634d85fc74b51e125207546d (WIN-03 merged).
No production Windows managed writes are enabled by this branch.

## Design and implemented scope

- Existing windows_peer.py matches both directions of an established IPv4
  loopback TCP connection against GetExtendedTcpTable, verifies the local PID
  and rechecks the peer creation generation. Existing cohort ownership is
  matched against the original Job Object root handle, not a port or PID alone.
- windows_ports.py adds explicit listener discovery using the owner-PID
  listener table. A missing, duplicate, wildcard or wrong-generation listener
  is not verified. The stock PCSX2 Windows PINE source binds INADDR_LOOPBACK.
- PortReservations holds up to eight distinct OS-assigned IPv4 loopback
  ports, with SO_EXCLUSIVEADDRUSE on Windows. A stock emulator cannot inherit
  this socket: release-to-bind is non-atomic and must be followed by listener
  and established-peer verification. Profile configuration/launch handoff
  is not yet automated; the existing launch plan still uses explicit slots.
- CohortWindowsBackend(cohort, strict_discovery=True) restricts configured
  hub slot resolution to the intended live root's listener and checks the
  same listener in owned connection snapshots. The default qualification
  behavior and Linux paths remain unchanged. The full-generation snapshot,
  epoch and pin interfaces from WIN-03 remain intact.
- The qualification adapter remains observation_only. No unverified or
  verified cohort is permitted writable managed admission yet. Legacy manual
  retail operation is not changed.
- New tests cover listener parsing/truncation, identity and table drift,
  ambiguous or wildcard listeners, strict adapter checks, port collisions,
  and simultaneous native synthetic loopback children.

## Run and record evidence

From the repository root:

```text
python -m unittest tests.test_win04_windows_ports tests.test_windows_peer tests.test_windows_cohort tests.test_win03_continuity -v
python -m unittest discover -v
```

On native Windows with independently configured idle emulators and no other
PINE clients, run:

```text
python tools/win04_pine_benchmark.py 28011 28012 --samples 1000
```

The benchmark uses only metadata requests on persistent local sockets.
It reports median, p95, maximum latency and metadata request throughput.
It is not a bulk guest-memory throughput benchmark, nor a qualification of
the ownership-check overhead. Those measurements remain outstanding.
Record OS/build, Python, emulator version, endpoint ports, test output and
benchmark JSON. Repeat after native emulator launch and controlled replacement.
Do not enable managed writes until endpoint association and profile isolation
have passed actual Windows qualification.

## Status

Source changes and tests are staged in the WIN-04 branch. Full regression
and native Windows tests have not been executed in this development session.
No CI workflows have been created or enabled.

References:
- https://learn.microsoft.com/en-us/windows/win32/api/iphlpapi/nf-iphlpapi-getextendedtcptable
- https://learn.microsoft.com/en-us/windows/win32/api/tcpmib/ns-tcpmib-mib_tcprow_owner_pid
- https://github.com/PCSX2/pcsx2/blob/master/pcsx2/PINE.cpp
