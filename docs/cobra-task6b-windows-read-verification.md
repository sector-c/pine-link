# Task 6B: bounded Windows read verification experiment

Status: opt-in diagnostic candidate, **not Windows-qualified**. The default
continues using the existing full verification on every operation. Linux,
other game engines, reader policy, hub lease policy, and native Cobra packet
rules are unchanged. Requires the same disposable EX profiles and fresh
process generations as the existing qualification route.

## Evidence and rationale

The supplied Windows combined session `94e6f04a...` initialized both EX
cabinets at length 55, mode 2/state 0x201, counters 397/399. Its retained
startup window showed a 13.295 ms median relay pass, 11.53 ms median verification
per pass, and 0.517 ms median sleep; neither cabinet reached mode 3. The
successful Linux combined reference had a 2.794 ms median startup pass. This
motivates a narrowly scoped read-path experiment, not a claim of causation.

## Policy

`PINE_COBRA_WINDOWS_FAST_READS=1` selects bounded read-side reuse for
`WindowsDirectPeer` only, after the existing one-time initialization and
`enable_relay()`. At every relay data read boundary, check the retained
process generation, the pinned connection epoch and cancellation. Full TCP
ownership corroboration is repeated if the last successful full check began
8 ms or more ago, if no successful full check exists, or if the inexpensive
checks consume the remaining interval. Failure invalidates evidence and is
propagated; no retry, replay, reconnect or new authorization. The interval is
an experimental initial half-frame budget, not a proven native deadline.

Full checks are unchanged for acquisition, initial arm, initialization,
metadata reads, explicit pair health, the existing pre/post-write boundaries
and hub lease verification. The native packet guards, mismatch budget, writer
contract and process-generation markers remain in force. This experiment does
reduce the frequency of independent TCP table corroboration around data
reads; retained handle/pin checks do not independently prove guest identity
or a same-process guest reset. Do not enable this outside the disposable
Windows qualification path. No claims of security against hostile local
processes, or atomic native memory access, are made.

## Run and compare

Extract this build separately. In Command Prompt:

```cmd
set "PINE_COBRA_TIMING=1" && set "PINE_COBRA_WINDOWS_FAST_READS=1" && call TEST_COBRA_LINK.cmd
```

Fully stop both emulator processes and the hub. Then:

```cmd
set "PINE_COBRA_TIMING=1" && set "PINE_COBRA_WINDOWS_FAST_READS=1" && call TEST_COBRA_ALL.cmd
```

For a control, clear `PINE_COBRA_WINDOWS_FAST_READS` and keep timing enabled.
Keep all other settings identical. The existing Windows evidence root is
`%LOCALAPPDATA%\PiNE-LINK-Cobra-Direct`. Preserve the complete new `session-*`
folder per run. Do not remove process-generation markers. Stop normally so
that evidence can finalize.

`peer-timing.json` identifies `read_verification_policy`, full verification
counts/timings and separate `fast_checks`/fast durations. The offline analyzer
now includes `peer_fast_check` in total verification time without counting
fallback full checks twice. Compare both categories, pass duration, native
mode/good and mismatch progression. The bounded startup/tail capture can
still truncate on long failures; check its explicit counters.

## Admission-length observation (Task 5 diagnostic only)

`Startup.observe()` previously silently returned `None` for a non-55-byte
length or counter below 250. It still refuses the same observations, but
records the observed packet-length histograms by native role, most recent
native state fields and rejection category. `run_pinned()` writes
`readiness.json` after startup returns or fails, even when the relay never
begins. A failure before construction of the Startup object may still lack
this file. No new guest-memory reads or writes are added. The native 55-byte
gate is deliberately unchanged: variable-length packet framing alone is not
proof of a safe cold initialization boundary. All four retained successful
Linux trials and the supplied initialized Windows failure show EX length
55/55 at admission; a live 13-byte EX cold-start case is not yet reproduced.

## Offline validation

Linux synthetic focused suite (both flags enabled): 58 discovered, 57 passed,
1 platform skip. Full repository suite, with both flags enabled and both
unset: 1491 discovered, 1460 passed, 1 failure, 13 errors, 17 skips in each.
The 14 failing/erroring test identities match the supplied baseline after
normalizing the test discovery package prefix. Ten new tests pass relative
to Task 6A combined. No new live Windows or Linux execution was performed
for this patch. The read-side speedup is not yet measured on Windows.
