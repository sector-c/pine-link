# WIN-04: Windows PINE transport qualification

Baseline: main f1a3f8bd79ea1890634d85fc74b51e125207546d (WIN-03 merged).
No production Windows managed writes are enabled by this branch.

## Implemented scope

- Existing windows_peer.py matches both directions of an established IPv4
  loopback TCP connection against GetExtendedTcpTable, verifies the local PID
  and rechecks the peer creation generation. Existing cohort ownership is
  matched against the original Job Object root handle, not a port or PID alone.
- windows_ports.py adds explicit listener discovery using the owner-PID
  listener table. A missing, duplicate, wildcard or wrong-generation listener
  is not verified.
- PortReservations holds up to eight distinct OS-assigned IPv4 loopback ports,
  with SO_EXCLUSIVEADDRUSE on Windows. The automatic qualification launch path
  acquires all profile locks, reserves ports, updates only EmuCore/PINESlot in
  each disposable profile, revalidates the plans, then releases each reservation
  immediately before launching its intended process. Duplicate old slots are
  allowed only in automatic mode; assigned slots must be distinct.
- Stock PCSX2 cannot inherit the reservation socket: release-to-bind is
  non-atomic. Automatic mode requires an owned listener both before and after
  established-peer correlation. A missing or foreign listener does not qualify.
- Port edits deliberately persist in the explicitly disposable profiles.
  They are in-place to preserve the file object and ACL, not crash-atomic.
  A failed edit or revalidation aborts launch; previously edited profiles
  can retain the new slot. Recreate the disposable profiles if uncertain.
  Existing trusted-parent, file and profile-isolation gates remain necessary.
- CohortWindowsBackend(cohort, strict_discovery=True) restricts configured
  hub slot resolution to the intended live root's listener, checks the
  listener in owned snapshots and refuses an unverified connection before
  PINE requests are issued. The full-generation snapshot, epoch and pin
  interfaces from WIN-03 remain intact.
- Both the default WindowsBackend and the qualification adapter remain
  observation-only for hub admission. Existing manual retail PINE operation
  is unchanged; transport observation does not authorize any guest write.
- Synthetic generic hub tests now inject a platform-neutral test backend
  instead of depending on the host's actual admission policy.

## Verification

Uploaded branch baseline: 628 tests, 619 passed, 9 native Windows skipped.
Expanded branch local Linux regression (Python 3.13.5): 639 tests,
630 passed, 9 native Windows skipped, zero failures. New coverage includes
automatic port handoff, preservation of profile settings, duplicate old slots,
edit failure, plan drift, foreign peer refusal, default Windows managed
admission refusal, reporting actual assigned ports, and benchmark identity
drift. Native Windows results are not claimed.

From the repository root:

```text
python -m unittest tests.test_win04_windows_ports tests.test_win04_automatic_ports tests.test_win04_benchmark tests.test_windows_peer tests.test_windows_cohort tests.test_win03_continuity tests.test_win02_qualify -v
python -m unittest discover -v
```

## Native Windows qualification

Use independently initialized, disposable profiles under a trusted parent
and a stock emulator with PINE enabled. First run the existing qualification
CLI as a dry run. To exercise OS-assigned ports, opt in:

```text
python tools/win02_qualify.py --emulator PATH_TO_EXE --cabinet PROFILE_A GAME_A --cabinet PROFILE_B GAME_B --automatic-ports --launch --confirm-disposable-profiles
```

Use actual local paths, quoting paths with spaces. This launches fresh owned
jobs, checks listeners and established peers, reports the actual assigned
ports, and cleans up the jobs before releasing their locks. It never authorizes
a relay. With automatic ports the dry run does not edit any configuration.

With independently configured idle emulators running and no other PINE client:

```text
python tools/win04_pine_benchmark.py 28011 28012 --samples 1000 --verify-peer
```

Substitute the actual ports. The tool reports metadata latency (median, p95,
maximum), request throughput and the separate cost of native peer evidence.
Optional --read-address with an explicitly known safe aligned guest RAM
address and --words (1 to 128) measures read-only guest payload throughput.
The benchmark is sequential per port and does not confer ownership.
It is not a simultaneous multi-cabinet or game-relay performance qualification.

Record OS/build, Python, emulator version, actual ports, test output and
benchmark JSON. Qualify actual stock-emulator listener behavior, release-to-bind
collision handling, process replacement, profile isolation and teardown before
enabling production managed writes. The release-to-bind race cannot be
eliminated by a reservation alone. No CI workflows have been created or enabled.

References:
- https://learn.microsoft.com/en-us/windows/win32/api/iphlpapi/nf-iphlpapi-getextendedtcptable
- https://learn.microsoft.com/en-us/windows/win32/api/tcpmib/ns-tcpmib-mib_tcprow_owner_pid
- https://github.com/PCSX2/pcsx2/blob/master/pcsx2/PINE.cpp
