# DA01 — Cobra direct attachment, initial admission gate

## Objective
Allow users to boot their independently configured original PCSX2x6 cabinets, then connect PiNE.LINK without a mandatory Cabinet Manager, persistent file edits, or termination of user-owned processes. Scope initially stock Linux PCSX2x6 0.2.22; EX/JP identification is not a claim of equivalent gameplay qualification.

## Source audit
- arcade_discovery.py already distinguishes arcade from retail, fingerprints both loaded games and orders complementary native PCB roles. pine_link.py uses read-only arcade observation by default.
- research/cobra_continuous_session.py accepts manually started endpoints; Startup detects revisions, checks native role ordering and calls the existing cold-state observer. It requires a pristine inactive mode-2/state-0x201 observation with matching original executable, native ownership state, stable packet records, complementary roles, counters >=250, length 55 and bounded counter skew. It does not establish a safe arbitrary late attach or hot reconnect.
- research/cobra_live_profile.py constructs the initialization plan from the observed cold state. There is no atomic compare/write or confirmed reset-independent restoration. Keep the existing pristine-state and no-retry gates.
- hub/cobra_admission.py authorizes explicitly owned disposable processes; research/cobra_managed.py closes the worker and disposes those processes. This lifecycle must remain separate from a future direct relay; do not remove the ownership checks to reuse managed disposal.
- pine_go.py supports pinned connection epochs. Linux backend exposes kernel Unix peer PID and process-generation identity. This is continuity evidence, not ownership or proof of independent storage. Windows TCP ownership/identity behavior requires separate work.

## Initial implementation
`python pine_link.py --cobra-direct-check /absolute/socket-a /absolute/socket-b` (Linux, optional --startup-timeout 1..300 seconds). This is a bounded read-only check, not a playable link session. Default arcade discovery and managed paths are unchanged.

Prerequisites: two independently configured cabinets, valid private SRAM/cards/NVRAM, native complementary PCB1/PCB2, matching exact revision, PINE enabled on distinct local Unix sockets, no other PINE tools connected. Native service menu assignment can persist across cold restart (see [cold-boot report](../reports/cobra-ex-cold-boot-admission-requalification-2026-11-29.md)); Experiment C itself did not confirm Pair Play. An independent manual EX retest demonstrated active cooperative gameplay with the explicit experimental phase-89 option. Do not infer JP gameplay equivalence.

The check uses the existing Startup in check-only mode, wraps metadata and read operations in pinned peer/epoch/socket-generation checks, rejects non-read batches and initialization callbacks, rejects duplicate endpoints/processes and closes its own connections. No emulator is launched, terminated, or intentionally written by this check. It does not verify storage isolation, prove a complete identity invariant across resets, reserve a connection for subsequent writes, or authorize a later relay. If rejected, inspect native configuration and restart both cabinets when necessary.

## Initial test evidence
11/11 focused synthetic tests passed using Python unittest discovery on locally reconstructed copies whose Git blob hashes matched the committed files:
- cobra_direct.py: a46725e9fa9e34ac45bd124e88bfbba82e470cce
- tests/test_cobra_direct.py: 841b852c36bc224f0a6b4ef815d331dc67606f1d

Tests exercise successful read-only checks, duplicate endpoints/processes/socket keys, missing process generation, unsupported backend, malformed/write commands, connection/socket/process replacement and attempted initialization. Tests use injected fake backend/client/Startup; not live emulator results or real Startup integration tests. Full checkout could not be cloned in the local runtime (DNS resolution failure); GitHub connector was used to read and commit. No complete repository regression run or native pair test yet.

## DA01 next gates
- [x] Initial existing discovery, startup, process ownership and cleanup audit.
- [ ] Verify exact permitted attachment window with independent EX cold boots; use real Startup and both local connections.
- [ ] Document and qualify native role assignment instructions for EX and JP.
- [ ] Integrate read-only check with normal discovery without automatic writes.
- [ ] Design a separately authorized user-owned relay lifecycle with bounded cancellation and no forced process disposal. Require cold restart after uncertain state; do not automatically reconnect or resume writes.
- [ ] Qualify explicit opt-in EX gameplay, repeat connections, Continue, transitions and dropout/rejoin; preserve phase-89 scope.
- [ ] Verify actual persistent files remain under native emulator control; distinguish legitimate game writes from PiNE.LINK changes.
- [ ] Independently qualify JP, native Windows and complete regressions.
- [ ] Enable normal automatic attachment only after admission and cleanup evidence.

No production writable direct attachment, live test or release claim is introduced in this initial change.


## Live EX read-only admission experiment (2026-11-30)

Scope: stock supplied PCSX2x6 0.2.22 Linux, two separately launched original EX test cabinets, no Cabinet Manager. Same extracted AppImage executable, separate explicit data roots, HOME/XDG runtime directories, dongles, NVRAM and SRAM; shared original CHD. Offline sacrificial SRAM copies prepared with the original EX dongle-derived checksum table (verified ELF/table digests), complementary PCB1/PCB2. This is not a new native service-menu assignment experiment.

**Exactness limitation:** The locally available `cobra_direct.py` matched branch Git blob `a46725e9fa9e34ac45bd124e88bfbba82e470cce`. GitHub clone failed (DNS). The experiment invoked its actual `check_pair` with a reconstructed/instrumented real Unix socket transport, Linux process identity/socket checks and EX-only startup predicate implementation based on reviewed source. This was not a byte-identical full checkout, not the production Startup import or CLI, and not a writable relay. The injected transport independently rejected every command other than metadata queries and read32 batches before transmission. No emulator modifications or guest initialization writes were made.

### Trial A: simultaneous boot
Both processes started; early missing socket and immediately present socket with unavailable metadata were rejected without writes. One emulator then aborted with exit -6, logging `Failed to open /GS.mem due to File exists` and GSLocalMemory allocation assertion. Source `pcsx2/GS/GS.cpp:1030ff` creates fixed POSIX shared memory name /GS.mem using exclusive creation and immediately unlinks it; simultaneous allocation can race. This is not a proven relay defect. Surviving emulator exited 0 on harness shutdown. No cgroup OOM kill. Do not alter emulator binaries or globally delete shared memory to work around this.

### Trial B: one-second stagger, LP_NUM_THREADS=2
Both original VMs executed their boot ELF. Times below relative to launch of second emulator, approximate wall time, not guest emulated time.

| Attempt | Start (s) | Duration (s) | Outcome | Native counters PCB1/PCB2 | Both alive after return |
| --- | ---: | ---: | --- | --- | --- |
| Early | 0.0 | <0.01 | PINE rejected metadata; closed | n/a | Yes |
| First sockets | 0.1 | <0.01 | PINE rejected metadata; closed | n/a | Yes |
| Booting | 5.1 | 24.94 | EX cold readiness observed | 426 / 405 | Yes |
| Later | 40.04 | 0.02 | EX cold readiness observed | 1018 / 997 | Yes |
| Reversed endpoint order | 43.06 | 0.02 | EX cold readiness, correct PCB order | 1199 / 1178 | Yes |

For all three successful observations: exact EX anchor and scheduler hash checks in reconstructed predicate, matching metadata, complementary roles, mode 2/state 0x201, flags 1/1, mirrors 0/0, lengths 55/55, counter skew 21, unchanged repeated state sample. No initialization applied. 26,543 total metadata/read-only IPC requests in Trial B (including two early rejected metadata requests). All check connections closed; emulator logs independently record disconnects, and later fresh checks observed increasing counters. Only the test harness subsequently requested normal window shutdown, both exit 0; sockets removed. No OOM kill in either trial. Both post-exit SRAM files had two checksum-valid native records and retained PCB1/PCB2 respectively; file bytes changed during native execution/shutdown, so do not claim byte-identical persistent data or new gameplay progress preservation.

### Implications and remaining gates
- Live preliminary evidence supports attachment after native boot without managed startup. Eligibility remained observable for at least the measured interval, not arbitrary late gameplay or hot reattach.
- Current check fails immediately when sockets are absent or metadata is not yet available; the startup timeout does not cover this initial acquisition. Ordinary discovery should wait/retry read-only acquisition before pinning, within a bounded policy, while keeping post-pin continuity failures terminal. Add tests for the distinction.
- Staggered manual launch avoided the observed GS allocation race in this trial; do not claim a universal fix.
- DA01.02/.05/.06/.07/.10/.12 advance partially. Full exact-checkout Startup/Pine/CLI live verification, repeated independent cold boots, storage trace, writable session cancellation, Pair Play, JP, Windows and full regression remain open. No runtime change or automatic writable discovery in this evidence commit.
