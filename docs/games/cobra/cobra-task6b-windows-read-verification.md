# Task 6B: Windows Cobra timing policy (timed ownership checks)

Status: default for the Windows EX direct qualification route, **still needs a
live Windows run to qualify**. Linux, other engines and native Cobra packet
rules are unchanged.

## Evidence

The supplied Windows combined session initialized both EX cabinets but never
reached mode 3: 13.3 ms median relay pass, 11.5 ms of it in verification,
PCB2 receiving 45% of PCB1's packets. On the Linux test rig a simulated check
cost reproduced this exactly. Per-check budget: about 0.03-0.05 ms on both EX
and JP (pass at 0.025 ms, fail at 0.05 ms and above, 21 runs). With a
simulated 0.45 ms Windows check, running the full check on a timer instead of
on every read passed on EX and JP, and PCB2/PCB1 balance returned to
0.98-1.00. With simulated 17 ms stalls (the Windows maximum) a 1 s timer
linked quickly and a 250 ms timer linked slowly. Alternating which cabinet is
served first did nothing on its own.

## Policy

`WindowsDirectPeer`:

- **Strict** (TCP table corroboration, retained process handle and pinned
  epoch) on every check before the relay starts: acquisition, pin, hub lease
  adoption, revision detection, initialization, arm and the one-time initial
  write. Every metadata read (`info`) stays strict, so a game or identity
  change is always caught by a full check.
- **While relaying**, every read and every write, including the pair health
  check before each write, runs a cheap check: cancellation, the retained
  process handle has not exited (`WaitForSingleObject(handle, 0)`), and the
  pinned connection epoch is unchanged.
- The full check runs at most once per second per cabinet, inline in the relay
  thread. The two cabinets' timers are offset by half a second. Any failed
  cheap check, failed operation or expired timer forces a full check; no
  evidence is reused after a failure.
- `Pine.connection_process_snapshot` now runs the TCP table walk **outside the
  PINE lock** and confirms the socket and epoch afterwards (any change fails
  closed), so a full check never stalls another thread's PINE exchange on the
  same connection (for example the reader bridge sharing a cabinet's client).

Native packet guards, mismatch budget, writer contract and process-generation
markers are unchanged.

Controls: `PINE_COBRA_WINDOWS_FULL_CHECKS=1` restores a full check on every
operation (A/B control). `PINE_COBRA_WINDOWS_FULL_CHECK_MS=50..1000` changes
the interval. `PINE_COBRA_WINDOWS_FAST_READS` is no longer used.

## Run and compare

```cmd
set "PINE_COBRA_TIMING=1" && call TEST_COBRA_LINK.cmd
```

Fully stop both emulators and the hub, then repeat with `TEST_COBRA_ALL.cmd`
(link plus both readers). For the control, add
`set "PINE_COBRA_WINDOWS_FULL_CHECKS=1"`. Keep every `session-*` folder under
`%LOCALAPPDATA%\PiNE-LINK-Cobra-Direct`. `peer-timing.json` reports
`read_verification_policy` (`timed-1000ms` or `full`), full check counts and
times, and `fast_checks` with their mean and max.

## Admission-length observation and later cold-start fix

The older Task 5 diagnostic tracked observed packet lengths, counters and
native readiness in `readiness.json`. Historically the EX qualification
candidate required 55-byte frames and refused a 13-byte cold-start record.

The integrated Cobra cold-start fix now uses the native link mode/state,
original signatures, stable framed transmit data and a pristine receive path
from `LiveMap.cold_plan` instead of requiring exactly 55 bytes. A 13-byte
frame is valid during native boot or reader initialization when **all** other
admission checks pass. To restore the old length gate as a diagnostic control,
set `PINE_COBRA_REQUIRE_55=1`. A short frame by itself never grants admission
and is not proof of a reader fault. These later changes supersede the original
Task 5 conclusion that a fixed 55-byte gate was mandatory.

## Offline validation

The initial Task 6B synthetic suite reported 57 passes and one platform skip.
Those were earlier measurements, not Windows qualification. The newer local
main21 patch set reported 1,723 tests without new failures relative to its
base; Windows emulator tests are still required before declaring this policy
production-qualified.
