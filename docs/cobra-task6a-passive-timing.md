# Task 6A: passive Cobra timing instrumentation (experimental)

This is a diagnostics-only change. No verification intervals, packet eligibility,
sequence budget, one-time arm marker, publication ordering, reconnect policy,
reader timeouts, or relay sleep duration are changed. Default is disabled.
No additional PINE reads or writes are issued. There is no scheduler yet.

## Windows comparison

Use fresh independent disposable Cobra EX processes for **every** run. Never
reuse a process after a writable arm. Do not reset or load a savestate. In a
Command Prompt opened in the repository:

```cmd
set "PINE_COBRA_TIMING=1"
call TEST_COBRA_LINK.cmd
```

After stopping the link and both emulators fully, repeat with:

```cmd
set "PINE_COBRA_TIMING=1"
call TEST_COBRA_ALL.cmd
```

Keep identical cabinet settings and game revision. Preserve each session's
whole evidence directory (the hub prints `COBRA HUB evidence:`). Turn off the
option for control runs with `set "PINE_COBRA_TIMING="`.
`Start.cmd` currently uses `py -3` when available; record the selected runtime
from the evidence. To explicitly compare installed Python 3.10 and 3.11+,
start the link with e.g. `py -3.10 pine_link.py --cobra-windows-qualification
--confirm-disposable --seconds 180 --slots 28011 28012` and then launch the two
independent configured PCSX2x6 cabinets yourself. Repeat with the other Python
version; for the combined test add `--reader-auto --reader-capture-prints
--reader-trace-cards`. Do not launch a second hub.

## Linux comparison

Enable the same environment variable with `PINE_COBRA_TIMING=1` before starting
an already qualified explicit or hub Cobra session on private local Unix PINE
sockets. Compare link-only and the opt-in dual-reader route using fresh process
generations. A Linux synthetic pass does not qualify Windows behavior.

## Evidence

`passive-timing.json` (schema 2) is written when the relay exits, including native
exceptions. Capture covers the relay invocation, not pre-relay admission; if no
relay begins there may be no file. Original `relay.jsonl` and Windows
`peer-timing.json` remain unchanged. The `relay_start` event anchors the original
trace's relative monotonic timestamps to the timing stream.

Each thread has a rolling buffer of at most 16,384 scalar events; at most eight
threads participate. Reader and hub events are included only for the current
cohort endpoints, and recording stops when the relay exits. `overwritten` and
`dropped_thread_events` disclose truncation. This is a recent window, not a full
session history. After the first native Linux run exposed rapid buffer turnover,
the recorder now retains an additional immutable startup prefix: up to 65,536
relay events, 16,384 events per reader thread, and 4,096 events per other participating thread, ending at the
first observed dual mode 3 / good 32 or relay termination. This is a diagnostic
boundary, not a new readiness or safety gate. A truncated prefix is explicitly
reported; the terminal rolling window is still available. The analyzer reports
the startup prefix independently rather than double-counting overlapping tail
samples. No packet payload, card track, or printer content is stored by
this instrumentation. The evidence write is deferred until relay exit; it can
add shutdown time. Timer resolution is a read-only Windows NT query, not a
change to the system timer, and does not guarantee a particular sleep duration.

Events:

- `pine_lock`: separate wait and hold durations for calls, connection snapshots,
  process snapshots and pin checks. Subsystem is relay, reader, hub or unclassified.
- `pine_exchange`: send/receive elapsed time (excludes acquisition of the lock and
  connection setup); failed exchanges are recorded and never retried by diagnostics.
- `peer_check`: Windows or Linux verification duration including any nested lock waits.
- `peer_operation`: direct read or write wrapper including its existing verification.
- `relay_pass`, `sleep`: loop duration (including sleep, if reached), requested and
  actual sleep. Passes which fault or take the phase-89 `continue` are recorded too.
- `relay_observation`: existing native mode, counters, expected, good and mismatch
  samples from both cabinets.
- `publication`: native counters, expected, original sequence and mismatch count;
  source observation, source recheck and destination recheck times, and write-wrapper
  start/end. Failed publication attempts are marked, not classified as consumed.
- `reader_step`: duration of the existing bridge step, by cabinet.

All durations use `perf_counter_ns`. A source recheck still requires the existing
native key to match. Elapsed source age is **not** an exact number of guest frames;
no new observation at the write instant is available. Do not infer packet receipt
from successful PINE write. Compare against the existing native receipt trace.

```cmd
py -3 tools\analyze_cobra_timing.py "PATH-TO-EVIDENCE-DIRECTORY" > timing-summary.json
```

The summary reports median, p95, p99, maximum, mean and sample count by event and
subsystem. Per-pass and per-peer-operation splits include verification, call lock
wait, actual exchange, sleep, and unattributed time. Verification already includes
its snapshot lock waits, so those should not be added a second time. Incomplete
retained spans are excluded from the split. Publication age distributions are
separate for exact and preceding sequences. Correlation is not causation; compare
similar workload and interpreter settings. No automatic verification optimization
is authorized by this tool.

## Qualification

Source baseline: `ee895d73813cfdc5858a0ab15abca76af062aac9` (user-supplied ZIP).
The baseline suite reports 1 failure, 13 errors, and 17 skips (1,472 tests).
Most errors relate to GT3 missing modules, mismatched API and a legacy INI parser
rejecting the new section. The hub's ordinary `--check-config` succeeds. Do not
interpret these existing failures as a timing regression or a clean main branch.
The timing patch is tested with instrumentation both enabled and disabled; native
Windows timing, real dual-reader contention and repeatable mode-3 linking still
require fresh live sessions. The native guard remains unchanged.

Local final comparison (Linux Python 3.13.5):

| Run | Discovered | Passed | Failures | Errors | Skipped |
|---|---:|---:|---:|---:|---:|
| Untouched source | 1472 | 1441 | 1 | 13 | 17 |
| Task 6A disabled | 1478 | 1447 | 1 | 13 | 17 |
| Task 6A enabled | 1478 | 1447 | 1 | 13 | 17 |

The named failure/error lists match exactly. Six additional tests pass. The
seven-test focused suite (including the original cold sequence fixture) passes.
A synthetic fake-socket microbenchmark (five rounds of 10,000 exchanges)
measured median 1.26 microseconds disabled and 5.78 microseconds enabled; this
is not native PINE latency or Windows timing. A PCSX2x6 Linux startup attempt
opened the original CHD but rejected the archived BIOS form before guest boot.
No real native handshake or Windows timing is claimed from this pass.

## Live Linux reference and startup-retention follow-up (2026-12-03)

Two fresh independent EX cabinets, stock supplied PCSX2x6 v0.2.22 Linux,
private profiles, configured null renderer, private Unix PINE sockets, original
CHD and boot ELF, no readers. The original supplied 2 MiB System 256 ROM
(`20040519-145634`) was copied and zero-extended to 4 MiB, selected explicitly
in each disposable profile, and identified by the emulator as COH-H System
256. Original uploaded files were not modified. The historical f3df9c3
Cobra SRAM/dongle helper logic was used for offline disposable SRAM copies:
original EX executable and native lookup-table hashes checked, both source
records validated, and output role/checksums verified. PCB2 preparation
changed six bytes relative to the original SRAM. No helper or proprietary
assets are added to the release. Both trials used the ordinary explicit
`--cobra-direct-session` route, not the automatic hub or combined reader route.
No verification interval, native packet rule, timing policy or arm contract
was altered. Host cgroup limit 4 GiB; no observed OOM or OOM kill.

| Observation | Trial A | Trial B (startup prefix) |
|---|---:|---:|
| Relay duration | 10.000 s | 10.002 s |
| First periodic sample with modes 3/3 and good 32/32 | 1.114 s | 1.246 s |
| Publications | 1165 | 1156 |
| Verified receipts | 1158 | 1149 |
| Expired | 5 | 5 |
| Publications not classified as receipt or expired | 2 | 2 |
| Relay exit / emulator exits | 0 / 0, 0 | 0 / 0, 0 |
| Maximum host loop gap | 51.307 ms | 75.910 ms |

Trial A exposed rolling-buffer turnover: 262,447 events overwritten, leaving
16,384 detailed events and 318 complete retained passes. The final source adds
bounded startup preservation. Trial B retained 24,789 startup events with zero
startup truncation, including 452 complete passes and 101 mode-2 publications.
The steady-state ring still wrapped as intended. The prefix reached the first
observed dual mode 3 / good 32 at 1.153 s after capture entry. No observation
of 0x308 occurred in the retained startup prefix; maximum observed mismatch
count was four.

| Timing metric | Trial A tail median | Trial B startup median | Trial B startup p95 |
|---|---:|---:|---:|
| Relay pass | 1.3972 ms | 1.7330 ms | 4.5477 ms |
| Verification per pass | 0.5163 ms | 0.6758 ms | 1.8846 ms |
| PINE exchange per pass | 0.1335 ms | 0.2844 ms | 1.1457 ms |
| Call lock wait per pass | 0.0010 ms | 0.0011 ms | 0.0031 ms |
| Actual sleep | 0.5798 ms | 0.5797 ms | 0.6121 ms |

Trial B startup mode-2 publications: 35 exact sequences (median host age
1.0244 ms) and 66 preceding sequences (median 1.0348 ms). A preceding
sequence is not by itself evidence of delayed host publication or failure.
An isolated verification span reached 69.096 ms during startup. The Linux
runtime therefore has occasional substantial scheduling/verification outliers,
but both sessions established native mode 3. This does not establish the
Windows cause, rule out Windows verification overhead, or qualify reader
contention. Host elapsed age is not a measured guest-frame count. No rendered
LINK ON 2 confirmation or gameplay qualification is claimed (null renderer).

Final full-suite results with startup retention: 1,480 discovered, 1,449 passed,
1 failure, 13 errors, 17 skips, both enabled and disabled. The named failure
and error lists exactly match the supplied main baseline. Seven focused timing
and two cold sequence guard tests passed. The startup-prefix tests verify both
preservation after rolling-tail overflow and explicit truncation on failure.
No Windows measurements or verification/sleep policy changes are included.

## Combined-reader Linux reference (2026-12-03)

The next trial uses the ordinary hub (`--reader-auto --cobra-auto --slots`
with the same two private Unix sockets), not the explicit direct-session
launcher. Fresh independently booted EX cabinets, the same null renderer,
checked complementary SRAM copies, and an isolated blank card library.
Card tracing and print capture enabled; no player input or print job issued.
A 45-second hub budget includes BIOS and reader initialization. Both original
reader handshakes completed; the hub transferred both pinned leases into one
cohort. No competing PINE connection or change to the existing native guards.

Trial 1 (source be9aa1a): native mode 3 / good 32 on both at 1.106 s after
capture entry; 16.280 s relay interval; 1,878 publications, 1,867 native receipts,
9 expirations, 2 pending at termination. Hub cancellation ended the relay
normally and both emulators exited 0. Both readers remained healthy throughout
that bounded interval. This is idle reader coexistence, not gameplay, card
rejection, physical print fidelity, or busy-reader qualification.

| Startup measurement | Explicit link-only B | Combined hub trial 1 |
|---|---:|---:|
| Complete retained passes | 452 | 282 |
| Median pass | 1.7330 ms | 2.7943 ms |
| p95 pass | 4.5477 ms | 7.7792 ms |
| Median verification/pass | 0.6758 ms | 1.4039 ms |
| p95 verification/pass | 1.8846 ms | 4.9779 ms |
| p95 call lock wait/pass | 0.0031 ms | 0.4068 ms |
| Median actual sleep | 0.5797 ms | 0.5816 ms |

The native handshake still succeeded with the readers active. A comparison
between different public routes is descriptive, not an isolated causal test.
Host cgroup memory reached its 4 GiB limit but no OOM kill occurred. The two
reader startup prefixes each exceeded their 4,096-event capacity (1,136 and
1,148 events omitted); the relay prefix remained complete. Increase only the
reader prefix cap to 16,384 events per thread, leaving the rolling ring,
relay prefix and hub budgets unchanged. Truncation remains explicit. No
verification, sleep, UART or native packet behavior changed.

Trial 2 (reader prefix capacity update): both reader handshakes and lease
transfer succeeded again; mode 3 / good 32 at 1.293 s after capture entry.
14.902 s relay interval, 1,716 publications, 1,712 native receipts, 2 expirations,
2 pending at termination. Both emulators and the hub exited 0. Startup prefix:
20,841 relay events, 5,953 and 5,856 reader events, 12 hub events, zero truncation
and no dropped threads. Startup median relay pass 2.7175 ms, p95 6.8728 ms;
median verification 1.4932 ms, p95 4.6556 ms. Both trials exercised idle
reader coexistence through original native link synchronization and normal
bounded shutdown; no gameplay or card transaction qualification is inferred.
Windows timing comparison remains the next evidence gate before changing
verification or relay sequencing.
