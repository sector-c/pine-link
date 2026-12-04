# DA01 — Cobra direct attachment, initial admission gate

## Objective
Allow users to boot their independently configured original PCSX2x6 cabinets, then connect PiNE.LINK without a mandatory Cabinet Manager, persistent file edits, or termination of user-owned processes. Scope initially stock Linux PCSX2x6 0.2.22; EX/JP identification is not a claim of equivalent gameplay qualification.

## Source audit
- arcade_discovery.py already distinguishes arcade from retail, fingerprints both loaded games and orders complementary native PCB roles. pine_link.py uses read-only arcade observation by default.
- research/cobra_continuous_session.py accepts manually started endpoints; Startup detects revisions, checks native role ordering and calls the existing cold-state observer. It requires a pristine inactive mode-2/state-0x201 observation with matching original executable, native ownership state, stable packet records, complementary roles, counters >=250, length 55 and bounded counter skew. It does not establish a safe arbitrary late attach or hot reconnect.
- research/cobra_live_profile.py constructs the initialization plan from the observed cold state. There is no atomic compare/write or confirmed reset-independent restoration. Keep the existing pristine-state and no-retry gates.
- hub/cobra_admission.py authorizes explicitly owned disposable processes; research/cobra_managed.py closes the worker and disposes those processes. This lifecycle must remain separate from a future direct relay; do not remove the ownership checks to reuse managed disposal.
- pine_sol.py supports pinned connection epochs. Linux backend exposes kernel Unix peer PID and process-generation identity. This is continuity evidence, not ownership or proof of independent storage. Windows TCP ownership/identity behavior requires separate work.

## Initial implementation
`python pine_link.py --cobra-direct-check /absolute/socket-a /absolute/socket-b` (Linux, optional --startup-timeout 1..300 seconds). This is a bounded read-only check, not a playable link session. Default arcade discovery and managed paths are unchanged.

Prerequisites: two independently configured cabinets, valid private SRAM/cards/NVRAM, native complementary PCB1/PCB2, matching exact revision, PINE enabled on distinct local Unix sockets, no other PINE tools connected. Native service menu assignment can persist across cold restart (see [cold-boot report](../../../reports/cobra-ex-cold-boot-admission-requalification-2026-11-29.md)); Experiment C itself did not confirm Pair Play. An independent manual EX retest demonstrated active cooperative gameplay with the explicit experimental phase-89 option. Do not infer JP gameplay equivalence.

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


## Bounded pre-pin waiting implementation and repeat live EX check

The explicit read-only command now retries transient absent sockets, refused/reset connections and unavailable game metadata before pinning either peer. Both candidate clients are closed before each retry; no reconnection/retry after pinning begins. One monotonic deadline covers acquisition and readiness. The underlying transport's per-request timeout may extend wall-clock completion slightly; this is not a hard real-time timeout. A valid Cobra arcade metadata tuple has an empty version field (observed nm00021 / 00000000 / empty); only require a nonempty serial and valid running/paused status at acquisition, leaving revision, role and cold-state validation to Startup.

Focused synthetic suite: 15/15 passed, including original 11 and four acquisition tests (missing sockets and unavailable metadata, timeout, post-pin loss without retry, shared deadline). Locally tested files matched branch Git blobs:
- cobra_direct.py: 2dd30329ead8137e6c59498c1c4788f06e9fd832
- tests/test_cobra_direct.py: 5f91d03967acfdd8fefcd3ba1f64606d439b9761

Repeat live EX check reused the two independently stopped test installations from the previous trial. No offline role rewrite between runs. Stock Linux PCSX2x6 0.2.22, staggered launches, same original read-only CHD, separate writable cabinet data. The new exact admission module was invoked through the same instrumented reconstructed transport and EX predicate described in the preceding report; full exact-checkout/production Startup/CLI qualification is still pending.

| Case | Result | Wall duration | Read-only IPC requests |
| --- | --- | --- | --- |
| Neither VM started, timeout 1 s | Expected acquisition timeout, all candidate clients closed | 1.00 s | 0 |
| Start check before either VM; launch both after check begins | EX readiness, PCB1/PCB2 correct, both VMs still alive | 35.04 s | 27,120 |
| Late check, reversed endpoint order | EX readiness, correct PCB order, both VMs still alive | 0.01 s | 40 |

The early successful result reported counters 436/406; later 615/580; both had mode 2, state 0x201, flags 1/1, mirrors 0/0 and length 55/55. The harness enforced metadata/read-only IPC and counted 27,160 requests total, zero initialization writes. All clients closed. Both emulators exited 0 after separate harness shutdown; both sockets removed. No observed cgroup OOM kill. This demonstrates one invocation can wait from before launch to native readiness and that repeated read-only attachment is possible across cold restarts in this Linux EX test scope.

No normal automatic discovery changes, writable direct relay, JP/Windows qualification, or gameplay test in this pass. Exact full checkout remains blocked by local GitHub DNS resolution. Next: exact production transport and Startup integration test, then explicitly authorized writable session design with cancellation and no disposal of external VMs. Do not enable ordinary writable discovery yet.


## Exact uploaded branch qualification (2026-11-30)

User supplied GitHub branch ZIP with archive comment `ea060618b6d2806965dbf27ba9a916bf52cf9105`, SHA-256 `a3ab9e2e6f64a636a36f8bda434195485b16e6c4eb5f19f7ffba983845686c90`. Extracted full snapshot; verified admission and focused test Git blob hashes against the previous commit evidence. No source modifications or reconstructed dependencies in these runs. `python -m unittest discover -s tests -p test_cobra_direct.py`: 15/15 passed. Full `python -m unittest discover -s tests`: 856 discovered, 841 passed, 15 skipped, zero failures/errors, exit 0 (5.336 s reported). Native Windows and skipped scenarios are not qualified by this result.

### Exact production CLI live EX retest
Ran the actual uploaded `pine_link.py --cobra-direct-check` as a separate process, importing production Pine, LinuxBackend, Startup and LiveMap, against the same independent sacrificial EX installations, stock extracted PCSX2x6 0.2.22 and original shared CHD. No role rewrite between experiments. Separate external harness launched emulators one second apart, with private HOME/runtime and LP_NUM_THREADS=2, and later shut them down; PiNE.LINK did not launch or dispose them. Xvfb/Openbox, 4 GiB cgroup.

| Attempt | CLI exit | Wall time including Python startup | Result |
| --- | --- | --- | --- |
| Neither VM running; startup-timeout 1 | 1 | 2.01 s | Expected acquisition timeout, no initialization attempted |
| Start CLI before either VM; startup-timeout 75 | 0 | 32.45 s | cobra.ex, correct native PCB order, both emulator processes alive after return |
| Later check with reversed endpoints; startup-timeout 20 | 0 | 1.22 s | cobra.ex, same correct native PCB order, both processes alive after return |

Both positive CLI outputs: "Cold readiness observed; no relay started, no VM writes. Emulators remain user-owned." Emulator logs independently show disconnect after each check and reconnection for the later check. Both external harness shutdown exit codes 0; logs record native ACSRAM saves; sockets removed. Production `cobra_dongle.dongle_table` and `cobra_sram.inspect` verified both post-exit 32768-byte SRAM files with valid native records and roles PCB1/PCB2. No observed OOM kill. This run did not instrument IPC packets; zero writes is the intended enforced read-only code path plus successful check-only result, not a new measured wire-level count. Previous instrumented reconstructed tests remain separate evidence. No game progression or new score preservation test.

The exact snapshot regression and actual production Linux EX read-only CLI gates are now passed. This does not qualify arbitrary late attach, JP, Windows, writable direct relay, cooperative gameplay, filesystem-write tracing or automatic ordinary discovery. The next implementation step is explicit authorized writable session design, including cancellation, bounded join/cleanup, no external process disposal, and cold-restart requirement after uncertain state. Existing managed gates remain unchanged.


## Explicit writable EX direct-session implementation (2026-11-30)

`python pine_link.py --cobra-direct-session /absolute/socket-a /absolute/socket-b --evidence NEW_DIRECTORY --confirm-disposable [--startup-timeout 130] [--seconds 180]`

Linux Unix sockets, EX only. This is an experimental bounded test mode, not ordinary automatic discovery. The operator must supply independently configured disposable cabinets with private writable data, complementary native roles and the same original EX revision, no other PINE client, no reset or save-state load during the session, and a new evidence directory outside cabinet data. The command does not verify storage independence or the directory's relation to cabinet paths. The existing EX phase-89 environment opt-in is preserved; no change to the relay engine or owned process disposal.

- Share the existing pinned acquisition context between the check and session. The read-only check remains read-only.
- Run the existing EX Startup and relay synchronously in the foreground. No process launch or disposal, no separate relay worker, no guest reinitialization retry.
- Before any initialization attempt, create exclusive process-generation markers in a private per-UID directory under /tmp. Check before readiness and reserve before arm. A partial claim is conservative. Neither successful nor cancelled sessions remove markers. This is a cooperative local interlock, not a tamper-proof durable recovery journal; deleting the directory, temporary-directory cleanup or using another tool can bypass it. Marker cleanup/retention policy is pending.
- Allow only the exact native initialization batch for the detected role, once, then the existing contiguous EX RX-body/header-last write contract. No arbitrary memory-write API or remote input. Existing engine verifies source packet/state; the wrapper does not independently prove packet semantics or atomic publication.
- Check cancellation and peer identity/connection continuity around IPC, and both peers before writes. SIGINT/SIGTERM request cancellation rather than interrupting a request in flight. Synchronous socket operations may delay cancellation; this is not a hard real-time guarantee. No claim of atomic write or clean native transport restoration.
- Stop closes IPC only. Both externally started VMs remain user-owned; require complete restart before further writable sessions. A native game may remain in linked or pending state; do not promise seamless return to standalone play without restart.

### Exact code regression
Modified the user-supplied complete branch snapshot ea060618b6d2806965dbf27ba9a916bf52cf9105; subsequent 6003db5 changed documentation only. Focused discovery: 25/25 passed (15 existing plus 10 new). Full unittest discovery: 866 discovered, 851 passed, 15 skipped, zero failures/errors, 5.158 s. Tested local blobs equal remote branch blobs:
- cobra_direct.py fe7ad5e9a7caee8f7f0d0bbac2b4d908f4780df9
- cobra_direct_session.py a01492e3ea1348a1b37bfd9c5e77233bfc6b9c5f
- pine_link.py b4a24fe1e7f70eeb53ac17d956f0e5531031f670
- tests/test_cobra_direct_session.py 3ed934c6df67f34a6ec06cca713846c06ab9cd4f

### First live writable EX trial: cancel
Actual production CLI, Pine, LinuxBackend, Startup, LiveMap and unchanged continuous relay. Original stock Linux 0.2.22 AppImage binary extracted, original EX, shared CHD and separate existing sacrificial cabinet data, no offline role rewrite. External harness starts both VMs one second apart with separate runtime/HOME, null audio, Xvfb/Openbox, LP_NUM_THREADS=2; command started before either emulator. Explicit EX phase89 environment opt-in set, but no gameplay selection/phase89 transition tested.

Initialization file appeared 33.62 s after harness start. Native flags read back 0x61/0x69, mode 2/state 0x201. At 6.00 s of relay, SIGINT produced exit 130; 0.266 s from signal to process exit. PCB1/2: publications 349/347; receipts 347/345; expired 1/1. Last sample: mode 3 on both, good 32/32, native states 0x200/0x300, pending both true. No attempt to restore or clear native pending state. Both VMs alive after relay exit, and both answered independent production Pine.info calls reporting running. Same-process second writable invocation rejected explicitly by interlock (exit 1). External harness then shut both down normally (exit 0/0, sockets removed). Post-exit production dongle_table/inspect validated both 32 KiB SRAM files and native roles 1/2. No OOM kill observed.

No gameplay, high-score or progress-generation test. Packet receipts and active mode are handshake/transport evidence, not cooperative combat or full Pair Play. No independent wire-level accounting of all guest writes or filesystem writes. Windows, JP and automatic writable discovery remain unqualified.

### Second live writable EX trial: fresh processes, bounded completion
Same two test cabinets, no SRAM rewrite, new emulator process generations after complete shutdown. New explicit direct session started before boot. Initialization at 32.29 s; 8-second bounded relay completed with exit 0 (8.188 s wall time from observing initialization evidence to CLI exit). PCB1/2: publications 468/462, verified native receipts 466/459, expired 1/2. Both mode 3, good 32/32 at final sample; both had pending traffic, so no native restoration claim. Both VMs alive and answered fresh metadata after exit and same-process retry (which was correctly rejected). External harness shut down both normally (0/0), sockets removed, both SRAM records checksum-valid with original complementary native roles. Cgroup oom/oom_kill remained zero. Both live runs together: 1,626 publications, 1,617 receipts, 5 expired observations, with remaining pending/uncertain traffic not classified as consumed. No full Pair Play test. This confirms both cancellation and bounded completion, repeat attachment across fresh cold boots, and same-process rejection on the explicit Linux EX path.

## Rendered Pair Play qualification attempt (2026-11-30)

Tested exact local changed code matching PR blobs: cobra_direct.py fe7ad5e9a7caee8f7f0d0bbac2b4d908f4780df9, cobra_direct_session.py a01492e3ea1348a1b37bfd9c5e77233bfc6b9c5f, pine_link.py b4a24fe1e7f70eeb53ac17d956f0e5531031f670, unchanged relay 47d26cc1474a28e74cde3f5a09b1ec04dbdcacf4. Same independent Linux EX test cabinets, original executable/media, separate writable files, new processes, external harness, phase-89 experimental opt-in. Offline test-only input configuration mapped mouse aim/trigger and keyboard coins/pedal. Initial attempt used existing null renderer, was cancelled after initialization, both VMs exited normally after external shutdown; no gameplay evidence from that run. Repeat switched both stopped test cabinets to OpenGL and one software-renderer extra thread, no SRAM role rewrite. Four CPU quota, 4 GiB memory limit, LP_NUM_THREADS=2.

Rendered trial: initialization 32.35 s from harness start. Native credits and pedal entered player-count selection; pointer movement to right card and native mouse trigger confirmed both players in two-player cooperative mode, as shown on both original screens (Cobra/Lady). Selected Normal on both with native gun input, both progressed through Psycho-Shot tutorial with matching tutorial visuals. Screenshots retained privately, not committed. No game-code patches, save states, guest selection/score/phase writes or VM stepping. At relay time 103.143944 s phase-89 gate waited; at 103.209917 s native diagnostic showed PCB1 local phase 86/peer 88, PCB2 local phase 89/peer 86, selection 6 on both. At 103.277774 s relay rejected stable PCB2 mode 3/state 0x308, good 32, command 0, length 55, counter 6173. Existing valid-state predicate admits base, base|1 and base|2 for cold sessions, not base|8. No phase-89 gate release; neither independent live Story 1 combat view nor Area 2 verified. Do not interpret the tutorial's example score as actual player score. The native meaning of bit 0x8 and causal relation to timing/barrier/extra direct-peer checks are unresolved; do not widen the write predicate on this evidence.

| Metric | PCB1 | PCB2 |
| --- | ---: | ---: |
| Publications | 5572 | 5430 |
| Verified native receipts | 5555 | 5407 |
| Expired observations | 17 | 22 |

Maximum observed publication skew 20 counter ticks, maximum host loop gap 0.068599 s. Relay exit 1 as expected for unexpected state, both VMs alive and responsive after close. Same-process writable retry rejected, external harness graceful SIGINT shutdown 0/0, sockets removed. Production dongle_table/inspect verified both post-exit 32 KiB SRAM records and PCB1/2. Cgroup OOM/OOM-kill counters remained 0. OpenGL speed varied (observed 53–100%); host performance is a confounder, not an established cause. No full Pair Play gameplay acceptance. Next investigate the native transient 0x308 state and whether a controlled lower rendering load/repeat avoids it; preserve fail-closed policy.


## Native sequence-error diagnosis and follow-up experiments (2026-11-30)

Static analysis of original EX executable recovered privately in memory from the supplied CBR2 dongle (SHA-256 61876aaebfd02ad8793ac9b887ee01432d91e8f47c896d5e50e8678fa8f34e89; private temporary ELF, no original bytes committed) used llvm-objdump. In the original receive handler at 0x1d1dd0:
- 0x1d1e88–0x1d1ea4 compares the incoming byte at offset 6 with context+0x4d (expected sequence); equality increments expected modulo 256 and clears context+0x4c (mismatch count).
- 0x1d1eb0–0x1d1edc increments mismatch count on inequality; on reaching eight it caps the count at eight and ORs state with 0x8. Below eight, control goes to the common return-state check at 0x1d1ef4; a nonzero low state byte returns -1, otherwise it clears RX header and proceeds. Thus a preceding sequence can dispatch without advancing expected, but repeated mismatches are not indefinitely harmless.
- 0x1d2304–0x1d2320 compares the native timing/error word with 30 and falls back to mode 2 if greater. Do not admit mode 2 after both links have reached mode 3, change sequence fields, reset guest error counters, fabricate phase records or widen allowed state.
- 0x1d21f4–0x1d2208 emits the context expected and acknowledgement bytes. Native producer/receiver feedback is coupled.

Private trace from the failed rendered trial confirms the sequence mechanism: eight successive publications to PCB2 after gate wait, all distinct source counters, expected 79 and transmitted 78, from destination counters 6165..6172. The terminal seqword low byte is 8, expected 79, ack 79, state 0x308. The old per-identical-source repeat limit does not bound these distinct-counter preceding-sequence frames. 0x308 was a real native error indication, not permission to resume. Causality of the different phase timing versus host performance remains unproven.

### Experimental variant 1: exact sequence throughout phase89 gate
Commit f3df9c3 adds explicit `COBRA_EXPERIMENT_PHASE89_STRICT_SEQUENCE=1` (requires existing EX phase89 opt-in); no change outside gate. Three focused predicate tests passed, full 869 tests discovered, 854 passed, 15 skipped. Live stock EX, same rendered settings and private independent profiles as previous trial, original inputs, new processes, no role edits. Both cabinets confirmed cooperative play and Normal, progressed through tutorial. Initialization 33.25 s. Gate wait t=98.187630, at t=98.617097 both local phase 89 but remote 86/88. Only one publication after gate opened, exact seq 39 expected 39; subsequent both expected 40 and gate rejected sequence, withheld phase89 traffic. No 0x308 observed. Native mode fallback PCB2 at t=98.712022 (0.524392 s after gate wait); gate never released. 10,758 publications and 10,735 verified receipts; 23 expired observations. The exact-only gate can deadlock feedback until the game times out; it is not a fix. Both external processes alive and responsive after stop, same-process retry rejected, harness shutdown 0/0, both SRAM checksum/roles valid, no OOM. No active independent gameplay.

### Experimental variant 2: budgeted paired release
Separate nested opt-in `COBRA_EXPERIMENT_PHASE89_BUDGETED_RELEASE=1` (requires both existing EX phase89 and strict sequence flags). While waiting for both native phase89 producers, exact sequence only for ordinary traffic; at the existing paired release validation, allow exact or preceding sequence with native mismatch count <=6 for a preceding sequence, and reject count >=8. One count of margin below native threshold after the proposed preceding-sequence dispatch. Both original producers, destination revalidation, pending accounting, skew, packet format and existing state checks remain in place. No guest counter/sequence rewrite and no fabricated packet. This is a test hypothesis; concurrent guest activity can still invalidate a host observation, and allowing the paired release does not prove consumption. Added scalar gate-release expected/sequences/mismatches diagnostics.

Full local suite: 870 tests discovered, 855 passed, 15 skipped, zero failures/errors; four focused predicate tests passed. Exact local Git blobs match branch: relay 08e2f6a966a62f795e3aae4c34c0ca75ee356799, test f4b1c7f5690237c5d1cebb6710a42a2d27ab5b0b. The default and JP path remain unchanged in sequence acceptance (extra scalar gate trace fields for existing EX opt-in). No production promotion.

#### Budgeted-release native trial result
Same rendered EX profiles, fresh independently launched stock processes, original inputs, flags enabled only for this test. Initialization 33.57 s; both cooperative selection and Normal confirmed. Gate wait at 69.046649 s and release at 69.063682 s (17.032 ms). Original source counters 4515/4514, expected 222/223, original transmitted sequences 222/222, native mismatch counters 2/1 at paired validation. Both original phase89 records released. At 69.190899 s both native active transport states 0x600/0x700, mode 3, good 32/32; native cooperation records subsequently cleared normally. Both rendered screens displayed the post-tutorial story cutscene and original Story 1 casino entry HUD, score 0, timer 40.00, Lady showing WAIT on the last retained image. No proof of independent combat, scoring or movement. Both links sustained active transport until the terminal fault 112.173434 s (43.109753 s after gate release); 4,460 verified native receipts after gate release (PCB1/2 2265/2195). Total publications 6250/6044, receipts 6236/6028, expired 13/15. No 0x8 error state observed, no native mode fallback. Last sample: mode 3/3, states 0x600/0x700, pending both, good 32/32.

At rendered casino entry, speed dropped to 28%/24%, the 4 GiB cgroup reached peak 4,294,971,392 bytes, memory.events oom rose from 0 to 7, oom_kill from 0 to 1, PCB2 exit -9. Relay correctly rejected changed peer and exited 1. PCB1 remained alive until independent harness shutdown 0; PCB2 stale socket remained. Both post-exit SRAM copies still checksum-valid with original roles, but forced kill is not proof of save flush. No same-process retry in this trial because both processes were not alive. No native emulator/process termination by PiNE.LINK.

Result: first successful phase89 release and subsequent active transport using the explicit DA01 direct-session path, not full playable Pair Play. The exact-only experiment failed and the budgeted experiment is promising but only one partially completed run, confounded by host memory exhaustion. Retain all new flags disabled by default. Next use an adequately provisioned or validated lower-memory renderer configuration, repeat the same experiment and verify separate active combat views with independent scoring, then Area 1 clear and Area 2 entry. No automatic discovery promotion, JP or Windows claims.


## Host memory-pressure audit and no-relay controls

Idle cgroup initially 523 MiB, limit 4096 MiB, no host swap. No leftover emulator, relay, Xvfb, extraction or disassembly processes. Baseline includes platform artifact daemon (~252 MiB RSS), Python kernel (~146 MiB RSS), server (~73 MiB), terminal service (~39 MiB); RSS values are not additive physical accounting. Historical OOM victim does not identify allocation source. The prior linked run lacked contemporaneous per-process telemetry.

Original gameplay harness performs no CHD hash or full-file read. Both manifests reference one CHD, CdvdPrecache=false, arcade ACATA_IO_CHD.cpp opens read-only and caches individual hunks. Only 124 header bytes inspected: 1,946,610,533 physical bytes, 41,110,142,976 logical bytes, 4096-byte hunks. Libchdr compressed map uses 12 bytes/hunk (~114.86 MiB per instance). No full-file precache call found in emulator source. Relay logs stream to disk (~7.7 MiB final log); its hashes are small communication/signature inputs. No obvious multi-GiB retained relay object, not proof of no leak.

Three separate no-relay controls used copied sacrificial cabinet data, original unmodified binaries, same shared CHD, Xvfb, LP_NUM_THREADS=2, staggered launches. Sampled cgroup and smaps_rollup; stopped at >=3450 MiB or bounded duration.

| Renderer | Sample time | Cgroup MiB | Cabinet PSS MiB | Result |
| --- | ---: | ---: | ---: | --- |
| OpenGL | 7.0 s | 3380 | 1339 / 1336 | boot |
| OpenGL | 33.2 s | 3442 | 1363 / 1363 | bounded end |
| Software | 4.9 s | 3427 | 1338 / 1336 | boot |
| Software | 13.0 s | 3476 | 1346 / 1347 | guard stop |
| Null | 4.9 s | 3459 | 1338 / 1337 | guard stop |

All shutdowns exit 0/0, no new OOM, no leftover live processes. Different initial page-cache levels confound cgroup totals; comparable PSS shows high baseline even without graphics or PiNE.LINK. OpenGL smaps showed ~884 MiB anonymous PSS and ~406 MiB PSS in each private instance's shared-memory backing. MemoryTypes.h allocates System 256-sized regions (128 MiB EE, 128 MiB IOP backing, 128 MiB ACRAM), but exact attribution of anonymous allocations remains unresolved. No exposed /dev/dri. Next compare per-process PSS and cgroup anon/file/shmem throughout matched gameplay stages; investigate allocations if needed. No proof of leak, no proof of absence of later leak; no validated renderer-only fix. No production code changes.


## Clean-workspace and instrumented memory retest

2026-11-30, stock Linux EX, explicit DA01 session with the three existing phase89 experiment flags. No networking or emulator source changes. Removed only three obsolete disposable profile pairs, reconstructed CTA archive (original split uploads retained) and intermediate private ELF; preserved raw logs, original media and source trees. Requested eviction of unused archive/ISO/CHD file-cache pages via POSIX_FADV_DONTNEED, not global cache dropping. Initial total cgroup usage 682 MiB, after cleanup 665 MiB (non-atomic samples); disk cleanup is not equivalent to RAM reclamation. No live abandoned VMs/tools or /dev/shm files. Host platform daemons retained.

New private sacrificial cabinet data from the original seed and stopped test configuration, no reused graphics caches; checksum-verified complementary roles, same stock executable and shared CHD. Sample cgroup total, anon, file, shmem, kernel and slab about every 250 ms, per-process smaps_rollup about once per second and largest VM mappings periodically and on growth. Non-cache estimate = total - (file - shmem), preserving shared memory. Thresholds: stop if estimated non-cache >=3750 MiB or total >=3990 MiB. Sampling and asynchronous allocation are not hard OOM prevention. Local code Git blobs matched branch: direct fe7ad5e9a7caee8f7f0d0bbac2b4d908f4780df9, session a01492e3ea1348a1b37bfd9c5e77233bfc6b9c5f, relay 08e2f6a966a62f795e3aae4c34c0ca75ee356799.

Found concrete environment overhead: minimal default workspace Python measured PSS 84831 KiB, same interpreter with -S 3814 KiB, /usr/bin/python3 3907 KiB. No project code needed site initialization. Trial A used default Python for monitor and relay, stopped by operator after 68.96 s at attract stage without gameplay inputs; relay PSS 82.8–88.6 MiB, peak cgroup 3919.78 MiB, peak estimated non-cache 3698.27 MiB. Trial B used -S for both, with fresh profile copies, positioned native windows during boot and issued original coin/pedal controls once the linked attract screen appeared. Not a perfectly matched A/B (different file-cache, window/input timing, native stages). Relay PSS 12.6–14.5 MiB during this trial.

| Trial B wall time | Stage | Total MiB | Est. non-cache MiB | Relay PSS MiB | PCB1 / PCB2 PSS MiB |
| --- | --- | ---: | ---: | ---: | ---: |
| 9.947 | Boot | 3597.09 | 3361.45 | 12.60 | 1407.94 / 1406.46 |
| 29.906 | Boot | 3646.76 | 3413.56 | 14.01 | 1430.67 / 1430.79 |
| 49.918 | Attract | 3783.13 | 3547.34 | 14.41 | 1496.97 / 1497.27 |
| 60.122 | Before successful native input | 3785.71 | 3549.05 | 14.47 | 1497.45 / 1497.32 |
| 66.998 | Player-count menu | 3906.33 | 3666.78 | 14.24 | 1518.57 / 1552.65 |
| 71.511 | Memory guard | 4022.37 | 3780.85 | 14.22 | 1539.56 / 1581.04 |

Both screens visually reached native player-count selection in B; guard stopped before cooperative confirmation. Anonymous cgroup memory rose from 2593.63 to 2824.03 MiB between 60.122 and 71.511 s (+230.40 MiB); shmem unchanged 824.86 MiB, ordinary file cache changed only ~5 MiB. Relay PSS did not increase. Per-process samples can lag the cgroup sample by a second, and PSS cannot be added to cgroup accounting directly. Large ~523.5 MiB anonymous mappings in each VM remained stable, so they do not explain the menu increment. Exact allocator/graphics attribution of the growth is unresolved; no evidence of a CHD full-file read or relay runaway at this point. The same host's 48-minute previous report recorded ~3138 MiB peak estimated non-cache but had a telemetry gap; exact older configuration not reproduced.

Both trials: relay exit 130, both VMs exit 0, Xvfb/window manager exit 0, no new oom or oom_kill events (7 and 1 unchanged). All experiment processes shut down and /dev/shm empty. Raw private telemetry and harness files retained locally; no raw game payloads committed. This supports a workspace overhead correction and identifies pre-game emulator anonymous-memory growth, not a proven leak or a solved long-game memory problem. Next match the player-count menu in a no-relay standalone control, use a lower-overhead allocator/renderer configuration only as separate controlled experiment, then repeat Pair Play. No gameplay promotion or release claim.

## Development disposition: provisionally functional EX protocol

Following review of the current direct session and relay against the previously exercised main research relay (blob 47d26cc1474a28e74cde3f5a09b1ec04dbdcacf4), treat Cobra EX local gameplay protocol as provisionally functional for continued development. The earlier Area 1 clear and active Area 2 evidence remains valid for that earlier research configuration; the newer direct path has demonstrated mutual cooperative selection, tutorial, phase89 release and Story 1 entry. The optional sequence policy is limited to the initial handoff, and ordinary sequence acceptance, publication and receipt logic resumes afterward. New per-call continuity checks and the initial handoff can still change timing and subsequent native state; sustained gameplay equivalence is not proven. The direct-session duration cap is currently 1800 seconds, below the earlier 2896.53-second research run. Native EX direct sustained combat, repeated handoffs, Area 2, and other downstream lifecycle tests remain open, not passed. No evidence currently implicates relay memory growth as the cause of the observed OOM; the instrumented retest instead found increasing emulator-associated anonymous memory with stable relay PSS. Defer the repeat full playthrough and workspace allocation investigation to downstream qualification rather than blocking protocol development. This disposition does not enable automatic writes, change experimental flag defaults, qualify JP or Windows, or authorize a release or merge. No runtime changes or new live tests in this review.

## Combined low-memory configuration retest

2026-11-30. New disposable copies of prior stopped lean profiles, removed copied graphics caches, evicted shared CHD file cache via POSIX_FADV_DONTNEED before launch. Stock EX OpenGL native 1x, texture_preloading=0 (previous 2), extrathreads=0 (previous 1), OsdShowGSStats=true, LP_NUM_THREADS=1 (previous 2), MALLOC_ARENA_MAX=2 and MALLOC_TRIM_THRESHOLD_=131072. Both monitor and relay launched with system Python -S. No protocol changes; local direct/session/relay blobs match previously documented branch hashes. Same 4 GiB limit, guard at estimated non-cache 3750 MiB or total 3990 MiB. Ordinary native credits/pedal and cooperative gun selection. First input invocation failed due missing Xauthority file; corrected before successful input. Screenshot evidence: linked attract, both player-count menus and both Normal/Extreme difficulty menus. The latter confirms progression beyond the previous guard stage, not actual combat. No phase89 or gameplay qualification.

| Elapsed seconds | Total MiB | Estimated non-cache MiB | Relay PSS MiB |
| --- | ---: | ---: | ---: |
| 10.066 | 3543.21 | 3352.37 | 13.15 |
| 29.888 | 3592.82 | 3401.55 | 14.16 |
| 49.989 | 3742.06 | 3518.65 | 14.52 |
| 60.001 | 3742.99 | 3519.84 | 14.57 |
| 85.919 | 3934.45 | 3694.86 | 14.35 |
| 96.155 | 3992.66 | 3758.53 | 14.59 |

Previous lean trial stopped at 71.511 s, peak total 4022.37 and estimated non-cache 3780.85 MiB; this trial stopped at 96.155 s, peak total 3992.66 and estimated non-cache 3758.53 MiB. Not a matched single-variable A/B: input timing, cache residency, allocator/thread settings and reached native stage differ. Observed attract at ~53 s, tracked GS VRAM 3.4 MB per cabinet; menu screenshot 10/18 MB; difficulty screenshot 11/11 MB. This overlay is not full process graphics/driver memory accounting. Anonymous memory rose from 2561.45 MiB at 60 s to 2798.41 MiB at guard; shmem stable 827.15 MiB. Guard PSS PCB1/2 1530.31/1590.90 MiB; relay 14.59 MiB. Relay publications 2860/2819, receipts 2847/2812, expired 12/6. Both emulators and display processes exit 0, relay exit 130, no new oom/oom_kill (7/1 unchanged), /dev/shm empty. Combined settings did not prevent approach to memory ceiling. No causal attribution to any single setting, no full-playthrough result, no runtime code changes. Retain provisional EX development disposition.


## DA02: automatic Cobra EX through the normal supervisor

The ordinary two-endpoint entry point now offers persistent opt-in automatic EX linking. Configure actual absolute, local Linux Unix socket paths (not numeric TCP slots), and independent disposable test cabinets with complementary native roles:

```ini
[PiNE.LINK]
mode = local
pine_slot = /absolute/cabinet1/runtime/pcsx2.sock.28181
second_pine_slot = /absolute/cabinet2/runtime/pcsx2.sock.28182
cobra_auto = true
```

Run `python pine_link.py` normally (or `--config PATH` for a separate INI). `--cobra-auto` opts in for one launch; `--cobra-observe-only` overrides the persistent setting. The shipped default remains false because EX is provisionally qualified; ordinary discovery remains read-only on JP, unsupported transports, unknown/mixed revisions and invalid roles. No game selection or separate Cobra session command after opt-in. The operator is responsible for private independent data, no other PINE client, no reset/save-state during linking, and a complete restart of both cabinets before another writable session.

The normal supervisor polls read-only until compatible EX with complementary IDs, closes discovery clients before fresh pinned acquisition, and invokes the existing direct session. Startup repeats fingerprint/native role/readiness checks on the pinned connections before arming. No emulator launch, process termination, persistent-data preparation or arbitrary profile-driven writes. Auto routing explicitly selects the already implemented budgeted phase89 policy without mutating the process environment; existing explicit research paths retain their prior flag semantics. No automatic retry following a handoff; success, cancellation or failure returns from this supervisor invocation. A subsequent invocation with the same armed process generations is still subject to the direct-session interlock. The existing 1800-second maximum active relay duration remains; ordinary --seconds is also respected through cooperative deadline checks. A normal supervisor deadline or user cancellation returns 0; unexpected session failure returns nonzero. Private evidence retained in a new temporary directory; no automatic trace cleanup yet. This is opt-in experimental local EX support, not automatic Windows TCP/JP support, eight-node hub integration or production gameplay certification.

Exact local tests: 880 discovered, 865 passed, 15 skipped, zero failures/errors; 10 new routing/configuration/handoff tests passed. Existing read-only, retail and managed paths retained their regression results. Local changed Git blob hashes matched committed branch hashes:
- pine_config.py 0cd8c8d7f2469bbd384d34fdfdfeb40671590daa
- pine_link.ini fbbd6dd0cb131d9cd63ad5ccf47557d9035928d0
- pine_link.py 5ffc9f3c07dd91e299a075eec25b1c22d6260fcd
- research/cobra_continuous_ex_jp_candidate.py 0af4899484d25faa664057f7a75e048ae41f0eca
- cobra_auto.py c3ab591fd9269a133e0da29b706f786882f481fc
- tests/test_cobra_auto.py 1bfe3fc5889c90851752bd9bfa84cee931166d9b

### Live ordinary CLI smoke test A
Stock PCSX2x6 0.2.22 EX, two fresh copies of stopped test cabinet data, original shared CHD, null renderer to isolate native communication rather than gameplay, lean system Python, memory guard. Started ordinary `pine_link.py SOCKET_B SOCKET_A --cobra-auto --seconds 58` before either emulator, with all phase89 experiment environment flags removed. Observed no endpoints, one endpoint, both metadata before fingerprint readiness, and temporary duplicate native roles (0,0) all handled read-only. Then compatible EX detected, native order corrected, fresh direct acquisition and initialization succeeded. Native relay ran 25.54 s, both modes 3, good counts 32/32, last states 0x200/0x300. Attempted publications 1510/1494 (one in-flight attempt not recorded as a completed publication), verified receipts 1507/1492, expired observations 2/1. Global deadline caused cooperative cancellation, normal CLI exit 0. Both VMs independently answered running metadata after relay exit, then external harness shutdown 0/0; both native SRAM checksums and complementary roles verified. Peak cgroup 3506.22 MiB, estimated non-cache peak 3271.16 MiB; OOM counters unchanged (7/1). No game inputs, rendered combat or new phase89 trial; this qualifies the automatic entry and link handshake only.

### Live ordinary CLI smoke test B: persistent configuration and same-process rejection
Fresh independently started emulator processes, copies of the prior stopped test cabinets without native role rewrites. Ordinary `python pine_link.py --config PATH` with the two socket paths, `cobra_auto=true` and 49-second global runtime in the INI; no special Cobra CLI or phase89 environment flags. Both linked in native order. 16.15 s active relay, publications 950/932, verified receipts 948/928, expired 1/4; final sampled modes 3/3 and good 32/32, native states 0x200/0x300. Normal CLI deadline exit 0. While both VMs were still running, repeated ordinary configuration invocation returned 1 with explicit previous-arm/full-restart rejection; no initialization evidence on that attempt. Both VMs remained responsive to independent metadata after the rejected retry. Harness shutdown 0/0, SRAM roles 1/2 and both checksums verified. Peak cgroup 3524.37 MiB, estimated non-cache 3270.35 MiB, no new OOM events. /dev/shm empty after cleanup. Combined two native automatic-route trials: 4875 verified receipts, two clean deadline exits, four clean VM exits, no process disposal by PiNE.LINK. Null-renderer handshake qualification only. Persistent-config normal automatic routing is demonstrated in the Linux EX experimental scope; production lifecycle, repeat phase89/gameplay, Windows, JP, hub integration and default enablement remain open.


## DA03: persistent automatic session lifecycle (2026-11-30)

Opt-in ordinary EX/Linux supervisor now continues after a direct handoff ends, including an unexpected loss of either peer. It records the two observed process generations before handoff, waits read-only for two distinct generations disjoint from that pair, and independently verifies the exact ordered generations again on fresh pinned connections before initialization. Missing evidence or a surviving old generation blocks all automatic routing until the fresh pair is observed. Even a pre-arm failed handoff conservatively requires fresh processes. The existing per-generation on-disk cooperative arm interlock is unchanged, including across supervisor invocations; no process launch, termination, guest recovery writes, or transport-state restoration. Prior session errors remain reflected in eventual supervisor exit status 1, even if a later session works. Global user shutdown/deadline remains cooperative. Automatic relay has no fixed runtime cap; explicit research CLI retains 1–1800 seconds. Existing native startup timing and state predicates, EX budgeted phase89 policy, packet semantics, and other route behavior remain unchanged.

Automatic evidence stream retains two complete-line 4 MiB segments per attempt, no raw source_payload field; recent host-loop gaps capped at 256 entries. Supervisor retains its own latest three attempt directories, pruning only paths it created; prior invocations' evidence and restart markers are not automatically cleaned. Evidence storage failures stop the session; logs are diagnostic, not complete archival records. Explicit research logging unchanged. Default auto opt-in remains false. This is not yet cross-platform or full production gameplay certification.

Exact local regression: 890 discovered, 875 passed, 15 skipped, zero failures/errors; 85 Cobra-focused tests passed. Ten additional tests over DA02, including simulated time beyond 1800 seconds, no unverified or duplicate process generations, exact discovery-to-pin match, one-survivor blocking, both-fresh handoff, bounded trace rotation and private per-supervisor retention. No live 30-minute session. Local modified source/test Git blobs match branch:
- cobra_auto.py 4ebf4fea6a5de17fbc455af8315d1f651ebc1ce8
- cobra_direct_session.py 5841f64b375b47cc71269ff6a84af8bb55bfdb43
- pine_link.py 5b6a128a553fbb138e03907660bc4472d21103d6
- research/cobra_continuous_ex_jp_candidate.py b2803c39f1b99a7dd04aad005983091225f2f6ab
- research/cobra_trace.py 57fcb31b556fadb149829bd5ed918878f875f282
- tests/test_cobra_auto.py 254404a5b2f47d10c47892ab39d5845699e205c3
- tests/test_cobra_direct_session.py 13d419174a91ca06baabb703e78077a2dd9bd989
- tests/test_cobra_trace.py 2b71ffa11d73693dd884f26d2e27071f750cff34

### Live trial A: one survivor and widely staggered restart
Stock Linux PCSX2x6 0.2.22 EX, independent disposable copies of stopped cabinets, original shared CHD, null renderer, lean Python, memory guard. Ordinary persistent-config entry point before either VM. First pair active at harness t=34.785 s, 621 verified native receipts during 5.402 s relay. Externally shut down PCB1, original PCB2 remained alive; same supervisor entered read-only fresh-generation wait at t=39.528 s. Started replacement PCB1 at t=39.529, waited 35 s; exactly one handoff remained, original PCB2 alive. Replaced PCB2 at t=75.920 (36.391 s after replacement PCB1). Supervisor recognized two new generations and attempted admission, but no initialization occurred before the harness's 75 s wait limit. No claim of specific native skew measurement; large boot-time separation is a plausible contributor, unchanged native readiness gate. Operator stopped harness, all four VM exits 0, supervisor exit 1 (earlier peer failure). Both SRAM roles and checksums validated. Peak cgroup 3583.86 MiB, estimated non-cache 3338.15 MiB, peak relay PSS 15.53 MiB. No new OOM.

### Live trial B: both fresh, close boot timing
Same stock configuration and same ordinary supervisor invocation across both pairs, no role rewrites. First pair active at 34.496 s; 607 verified receipts, relay 5.339 s. External PCB1 shutdown led to wait at 39.188 s; surviving original PCB2 alive until external shutdown. New PCB1/PCB2 launched at 40.709/41.712 s. Same supervisor PID 10837 automatically achieved mode 3/3 and good 32/32 at t=72.802 s with new process generations. Second relay 6.520 s, 745 verified receipts. On SIGINT, supervisor exited 1 reflecting the earlier fault, both replacement VMs still alive and independently responded to running metadata. All four external VM exits 0; both final SRAM records checksum-valid, roles PCB1/PCB2; /dev/shm empty. Peak cgroup 3514.77 MiB, non-cache 3291.05 MiB, relay PSS 14.98 MiB. No new OOM. Across both trials 1973 verified receipts across three active sessions; no source_payload fields in automatic traces. Logs remained below rotation threshold in live trials (rotation exercised synthetically). Both tests were native communication smoke tests, not rendered gameplay. Synchronized fresh-pair automatic reconnection proven in current EX/Linux scope; arbitrary widely staggered startup, repeat phase89, sustained gameplay, native Windows/JP, common hub integration and default enablement remain unqualified.


## DA04: common hub direct Cobra EX integration

Opt-in through the existing eight-slot hub: `python pine_link.py --hub --config PATH`, with `[PiNE.HUB]` and `cobra_auto=true`, or `--hub --cobra-auto`. The shipped configuration stays read-only; --cobra-observe-only overrides the opt-in. Existing two-endpoint DA03 route remains available. Linux verified local Unix sockets (including resolved unix-dir slots); no TCP/Windows, JP, managed process ownership or qualification-only backend bypass. The hub's protocol arbiter continues to select the first recognized game according to its existing policy; EX is an observation-only selection until the dedicated trusted direct admission path succeeds. The new direct driver is distinct from the owned Cobra driver, uses existing captured node tokens and pinned hub clients, validates native roles/fingerprints, and shares run_pinned initialization and relay with the DA03 direct session. One worker holds exclusive PINE command ownership per lease, hub skips leased nodes during discovery, other nodes remain discoverable. No new packet semantics or emulator filesystem/process management. A lease denotes reserved endpoints, not proof of native mode 3. Native role order is independent of logical slot order.

Exactly two eligible selected running EX members are required; additional matching eligible EX candidates before admission are deliberately treated as ambiguous rather than arbitrarily choosing a pair. Nonmatching nodes and already-active pair membership are unaffected; no hot membership change. After a lease ends, both next members must be fresh relative to the previous pair; existing disk arm markers also guard previously armed processes. Existing protocol reset suppresses the selected identity until its ordinary release policy permits selection. Stop requests cancellation and waits up to six seconds for worker quiescence; only after confirmation does hub close/unpin. If worker cleanup is unconfirmed and the worker is still alive, the hub quarantines both slots, blocks protocol switching and retains their pinned connections instead of racing worker access. There is no automatic deferred reclamation of those retained pins in this first implementation; restart the application after resolving the failure. Hub exit status follows its existing cleanup semantics (recoverable session faults are events, not necessarily nonzero exit). Evidence remains bounded per DA03. Ordinary managed Cobra and GT3 admission paths are not converted to non-owning drivers.

Exact local regression: 898 discovered, 883 passed, 15 skipped, zero failures/errors; 8/8 focused new direct-hub tests. Tests cover reversed native roles, unrelated node, duplicate roles and ambiguous three-node candidate group, both-fresh rearm, reset, generic arcade bypass refusal, simulated unconfirmed cleanup and configuration. No claim of exhaustive concurrency or physical eight-cabinet testing. Verified local Git blobs match branch:
- cobra_direct_session.py dad7895967c8b21ee89485841816a20710477a3e
- hub/manager.py 8285bd5b96bd087b51de9b414bff5f92eb8610d0
- hub/config.py 6fc3544c3eec4e2ab8d7c4ef630179b78ed46121
- hub/cli.py 25183c84893d542132ef296fe3614f19b6665206
- hub/cobra_direct.py 135c03334cbe3fda377c3afe455306f622a67ee9
- pine_link.ini 1e4ea069113cb7e3a979170d21232409ef07875e
- tests/test_hub_cobra_direct.py 2da498151d6c741c20da1832608c09e5850495f9

### Live common hub smoke and restart experiment
Actual normal hub CLI, stock Linux PCSX2x6 0.2.22 EX, independently launched disposable cabinets copied from stopped DA03 test data without role rewrites, original shared CHD, null renderer, lean Python, memory guard. Configured only logical slots 2 (PCB2) and 7 (PCB1); six blank slots disabled. Started hub before both VMs, no phase89 env flags. Detected fingerprint-pending and duplicate role (0,0) states without writes, then selected EX and acquired its dedicated direct lease. First active pair t=34.505 s from harness start; initialization evidence orders PCB1 then PCB2 despite reversed slots. Relay 5.668 s, publications 333/328, verified receipts 331/326, expired 1/1; modes 3/3. External shutdown PCB1 triggered session fault and end; original PCB2 remained alive and was then externally stopped. Replacements launched at 40.298 and 41.303 s. Same hub PID 11609 released/reselected protocol and established second lease with fresh processes, active t=72.930 s. Second relay 7.338 s, publications 430/416, verified receipts 427/413, expired 2/2; modes 3/3. Combined 1497 verified receipts across two sessions. SIGINT hub shutdown exit 0, both replacement VMs alive and answered independent running metadata queries after hub exit. Four external VM exits 0, final SRAM checksums and complementary PCB roles validated with production inspect/dongle_table, /dev/shm empty. No new OOM (7/1 unchanged), peak total 3484.89 MiB, estimated non-cache 3261.19 MiB, hub PSS peak 16.31 MiB. No raw packet payloads in automatic trace. Native handshake and lifecycle qualified for two nonadjacent logical slots; no rendered gameplay, arbitrary late start, multi-physical-node stress, native Windows/JP, UI readiness indicators or default enablement qualification. Provisional EX protocol status unchanged.


## DA05a: Windows direct read-only admission

Windows stock PCSX2x6 0.2.22 source PINE.cpp uses IPv4 TCP bound to INADDR_LOOPBACK under _WIN32. DA05a adds a native Windows branch to the existing direct-check CLI: `python pine_link.py --cobra-direct-check 28011 28012 --startup-timeout 130` (replace port numbers with the actual two independently configured PINE ports). Native EX only for this Windows check; Linux direct check unchanged. Requires both independently running cabinets, complementary native roles, no competing PINE client. No process launch, termination, game writes, disk role preparation, or storage-independence claim. The normal Windows backend remains observation-only and no automatic writable route is enabled.

The checker uses the existing WindowsBackend full process evidence (corroborated established IPv4 loopback TCP table rows in both directions, local half owned by current PiNE.LINK process, peer PID creation time). It pins the transport epoch, retains a query/synchronize-only process watch for each peer, and checks the watch and full connection evidence before and after inherited read-only operations. It uses the existing production EX Startup check-only predicate for fingerprint, role order and cold readiness. Missing pre-pin evidence is retryable with new connections within a shared deadline; after the first pin attempt, failure is terminal and ExitStack closes retained watches and clients. Numeric aliases of one port, remote/non-numeric endpoints, out-of-range ports, duplicate process generations and owned backend evidence are rejected. Mean/max per-check timing is printed for successful checks. These checks are not an atomic ownership lock, and repeated TCP-table lookups may be too costly for the live relay; do not infer native writable timing from this readiness check.

Local Linux regression: 913 discovered, 897 passed, 16 skipped, zero failures/errors. DA05a focused suite: 15 discovered, 14 passed, 1 native Windows test skipped. Thirteen mocked policy/lifecycle tests plus one actual IPv4 localhost TCP fixture using production Pine framing and synthetic generation evidence. Two fixture child servers accepted only metadata/read commands and remained alive after connection close, then exited normally. This fixture is not PCSX2x6 and does not exercise native Win32 APIs. Exact tested local Git blobs match branch:
- cobra_windows_direct.py 754522c034e49dd48773e3245aa64e56a4e58811
- cobra_direct.py 852193614ab547dceccb3506e13088c6dc6d8cde
- tests/test_cobra_windows_direct.py ca6918db855bc24c185079a29aa2d69e3a9bf6f4

Added .github/workflows/cobra-windows-direct.yml for native Windows loopback/process-watch tests using harmless Python child servers, no game files. Native Windows runtime unavailable in current Linux container; no Wine installed. No native workflow result available at time of this report. This is partial DA05 implementation, not native emulator qualification. Next: verify native CI, run read-only readiness and measure timing on two independent stock Windows EX cabinets, then design/qualify a narrow direct writable lease and per-user protected restart/evidence storage. Preserve observation-only default and existing managed qualification gates; Windows automatic writes remain unqualified. DA01–04 Linux provisional status unchanged.


## DA05b: explicit Windows writable qualification and common hub candidate

Implemented the remaining platform-specific candidate code without claiming native Windows qualification. The ordinary Windows backend and ordinary --cobra-auto remain observation-only. Two explicitly authorized, bounded qualification routes use the same EX Startup and relay as Linux:

- Standalone: `python pine_link.py --cobra-windows-direct-session 28011 28012 --confirm-disposable --seconds 90`
- Common hub: `python pine_link.py --hub --cobra-windows-qualification --confirm-disposable --seconds 90 28011 28012`

Use the actual distinct numeric loopback PINE ports, independent disposable EX installations with complementary native PCB identities, no competing PINE client, reset or savestate load. Both commands refuse non-Windows hosts. The hub requires the separate qualification flag, explicit confirmation and global runtime 1..1800 s. The experimental Windows hub path is not enabled by the ordinary config opt-in. It uses the existing selected EX protocol, exactly two eligible non-owned peers, exact captured node tokens, pinned transport epochs and retained query-only process watches. The dedicated trusted driver is the only Windows qualification exception to the hub observation-only gate; generic/owned/other arcade admission is unchanged. Watches are released after confirmed worker quiescence; bind failures release acquired watches and pins without arming. Normal fresh-pair gating and fail-closed cleanup remain in place. No changes to EX packet semantics, Linux write contract, native emulator ownership or persistent cabinet configuration.

Both qualification routes share the per-account cooperative restart store at %LOCALAPPDATA%/PiNE-LINK-Cobra-Direct. The LocalAppData parent must be trusted, local and free of reparse points; the existing native protected-DACL directory creation and verifier are reused, existing root must pass verification, no permissive root is repaired. Generation markers are exclusive-created and flushed before initialization, are not removed after uncertain writes, and the same root is used across standalone/hub invocations. Existing marker objects block rearm. This is not a defense against administrators, tampering by the same account or changing the environment/parent directory, nor a guarantee against power-loss durability of directory metadata. Evidence is in a fresh protected session subdirectory, bounded 2x4 MiB scalar trace plus initialization and peer timing; prior Windows evidence/markers retained for qualification, no cross-run pruning. Standalone uses existing native console shutdown controller, no emulator termination. Full TCP-table and retained-handle checks remain around reads and writes; their cost during real Windows native relay is unresolved. No generic capability promotion.

Exact local Linux regression: 929 discovered, 912 passed, 17 skipped, zero failures/errors. Windows-focused suite: 31 discovered, 29 passed, two native Windows tests skipped. Six new synthetic hub tests and nine new synthetic session tests cover protected-storage policy, persistent generation markers, cancellation, uncertain first write, shared contract, duplicate roles, retained-watch cleanup, default deny, EX-only qualification and fresh-pair rearm. Added native ACL smoke test and expanded Windows CI workflow (no game media); no workflow run result returned at time of review. Both native-only CLI commands explicitly refused on Linux. No actual Windows emulator, native API run or gameplay timing measured here. Local tested source/test hashes verified against branch:
- cobra_direct_session.py 781da1dac782f4d600ed7196ec9e9a56f12b3cb8
- cobra_windows_direct.py baf35007ea009df4c3426de9d5238d9ff59f22b8
- cobra_windows_session.py 9be4a99c23a25a55a01747186e1f34fc7c0a48f9
- pine_link.py 36b088c97e99848d74faa8501b77c6c9ca3d1d41
- hub/cobra_direct.py 906f40278b4eba1fca62b864f117ec86b25c37d2
- hub/manager.py a21633927beffa9f347d66cfa5502f9d038abd00
- hub/cli.py ae17e5b0335a1831121a1e6b3b8abd5b4b94d921
- tests/test_cobra_windows_session.py 637132e27b619356a94e42df9483f2fa09559002
- tests/test_hub_cobra_windows_direct.py 016b2d57b2e8824c75231d9ed9404f6d5114cf21

DA05 candidate implementation is available for native qualification. Remaining release gates: native CI, stock Windows EX read-only readiness and timing, native writable handshake and repeat/restart, verify actual private ACLs and independent native data persistence, qualify phase89 and gameplay as downstream tests. Do not mark Windows production support complete, remove qualification bounds, enable ordinary auto writes or claim native Windows gameplay before those results. Linux EX provisional status remains unchanged.


## DA06: revision-aware Linux JP direct connectivity (2026-11-30)

The earlier CBRLOAD-free research report established bounded native mode-3 relays on both original EX and JP revisions but did not qualify full JP cooperative gameplay. DA06 extends the shared non-owning direct session and Linux auto/hub admission to the already independently traced built-in CBR1 JP profile. No new guessed memory map or packet algorithm. Startup must detect exactly the expected built-in revision on both pinned peers; native PCB order and scheduler/ownership checks remain in effect. The write contract retains the selected revision's LiveMap for initialization and RX publication. EX initialization/RX batches are rejected on a JP-bound peer. Mixed revisions remain rejected. EX retains the opt-in budgeted phase89 gate; JP uses its existing ordinary J1 packet path, with no EX gate or invented JP phase handling. Automatic bounded diagnostics and indefinite lifecycle are supported for either revision. The explicit Linux direct-session command now accepts --revision jp (default ex unchanged). The existing cobra_auto=true opt-in now covers matching EX or matching JP pairs on verified local Unix sockets; shipped default stays false. The common hub leases exactly two selected eligible same-revision members in native role order. Windows qualification remains EX-only, including the Windows peer arm guard. No generic arcade-write capability promotion, emulator ownership, persistent role preparation, or changes to managed routes.

Exact local regression: 935 discovered, 918 passed, 17 skipped, zero failures/errors (6 net additional tests). New tests cover JP route selection and handoff policy, revision-bound initialization and RX validation, JP hub lease with unrelated EX node, and rejection of EX-specific phase89 policy on JP. Existing EX and Windows synthetic regressions retained. Tested changed runtime and test Git blobs verified against branch:
- cobra_direct_session.py faa05306e7889a1d79d2542490070fd58f9ed533
- cobra_windows_session.py b9e0f52365feef3593aed0cdcb022163d2bbbb3d
- cobra_auto.py 0c29c3bb72b6fc4f7b4d497c5da682d386f8affc
- pine_link.py 537f5363d53a17c435d1fd492e8b36664ce7cbb5
- pine_config.py 90c0d37eab478f217f7f6382658f536a0c83e354
- pine_link.ini 19fc7d733ba544286b187c6811103735f3f5a6b2
- hub/cli.py 6290f3168f10532ba946060e8fe2435bd08153f6
- hub/cobra_direct.py 06de686a836dd04b08735a594998ac1537ef58c1
- research/cobra_continuous_ex_jp_candidate.py 81ade1788b7f8ee25ff48b1d88894cd4b16264fc
- tests/test_cobra_auto.py 3cfd8356415761960685779fa1433b6d139a2535
- tests/test_cobra_direct_session.py 0b4d3371a61e892ad0cec073d0089c9c3849a1aa
- tests/test_hub_cobra_direct.py 5172305613e3b1ceaeadc69ba636da47135f32ea
- tests/test_hub_cobra_windows_direct.py 8f2b480c418105c38497beb22aa3a5ea903eca60
- tests/test_cobra_trace.py c1447723f87ad01a3a70c5d83c09000a65544839

### Live Linux JP qualification
Stock PCSX2x6 v0.2.22, original CBR1 JP dongles and shared original CHD, separate disposable profiles, native checksum table obtained from the original JP dongle with production dongle_table, original SRAM verified then copied with complementary PCB assignments offline for test setup only. No changes to original uploads or PiNE.LINK ownership of the emulators. Null renderer, lean Python, memory guard, staggered launches ~1 s. No EX phase89 flags.

Trial A: ordinary explicit --cobra-direct-session with --revision jp, reversed socket order, started before both VMs. Both mode3 and good 32/32 observed at harness t=45.000 s; relay t=9.482 s at cancellation. Native receipts 558/544 (1102), publications 559/547, expired 0/2. SIGINT exit 130, both emulators alive and answered fresh running metadata, external shutdown exits 0/0, checksum-valid SRAM PCB1/PCB2. Peak total 3549.09 MiB, non-cache 3300.41 MiB, relay PSS 14.63 MiB. This explicit trial preceded the auto/hub routing edits; the selected direct contract is unchanged, final relay edit only expands the unbounded guard, so bounded JP behavior is unchanged. Explicit research raw trace retained privately, not committed.

Trial B: same ordinary --hub persistent configuration with cobra_auto=true, logical slot 2 PCB2 and slot 7 PCB1. New copies of stopped JP cabinets, no role rewrites. Hub started before either VM, fingerprint-pending and duplicate roles (0,0) observed without arming. First active pair t=44.833 s, 624 verified receipts (319/305), 630 publications, 4 expired, relay 5.452 s. External PCB1 shutdown led to PINE rejected command and session end; surviving PCB2 remained alive. External shutdown of survivor followed by fresh boots at t=50.760/51.762 s. Same hub PID 13672 automatically reached second active pair at t=92.983 s, 688 receipts (352/336), 698 publications, 8 expired, relay 6.171 s. Both final samples mode3/3, good 32/32, native states 0x200/0x300. Hub SIGINT exit 0, both replacement VMs alive and responsive; all four VM exits 0. Both final SRAM roles/checksums validated. Bounded hub traces contained no raw source payload or phase89 events. Peak total 3563.46 MiB, non-cache 3288.50 MiB, hub PSS 16.90 MiB. All three sessions together 2414 verified receipts, six clean emulator exits, unchanged cgroup oom/oom_kill 7/1, /dev/shm empty after cleanup. No full gameplay, rendered cooperative selection, JP phase handoff or long-session qualification. No new live EX trial after revision refactor; synthetic regression passed. Ordinary two-endpoint JP auto routing is tested synthetically; common hub and explicit route tested live. Do not claim native Windows JP or production default-on support.


## Final experimental integration review (2026-11-30)

Native Windows execution is deferred as an acceptance task rather than a prerequisite for merging the experimental opt-in implementation. Shipped Cobra auto settings remain false; ordinary Windows automatic linking and Windows JP remain disabled. No production release or full rendered gameplay claim.

Final review found a test-discovery import issue: tests/test_cobra_direct_session.py imported a helper as a top-level module. The package-qualified import fixes repository-wide unittest discovery without changing runtime code (blob e9d0864f376876cb00cad950f41fe29a41798fb9). Both `/usr/bin/python3 -S -m unittest discover` and `/usr/bin/python3 -S -m unittest discover -s tests` completed with 935 discovered, 918 passed, 17 skipped, zero failures/errors. README now documents the direct opt-in and limitations.

Final revision-aware EX live smoke test: stock Linux PCSX2x6 0.2.22, fresh copies of stopped DA04 EX cabinets, no role rewrites, same original shared CHD, null renderer, lean Python, existing memory guard. Ordinary hub with persistent cobra_auto=true, reversed slots 2/7, started before both VMs; boots 1.001 s apart. Fingerprint pending and temporary duplicate roles rejected before arm. Active pair at harness t=34.727 s, both native mode 3 and good 32/32; relay 5.517 s, published 324/314, accepted 323/311 (634 total), expired 0/2. Hub SIGINT exit 0; both VMs alive and responded to fresh running metadata after hub exit, external shutdown exits 0/0. Production dongle_table and inspect confirmed EX and valid complementary SRAM PCB1/PCB2. Peak total 3484.88 MiB, hub PSS 16.49 MiB; cgroup oom/oom_kill counters unchanged (7/1), /dev/shm empty. This closes the post-DA06 live EX handshake regression gap, not a repeat of rendered phase89 or extended gameplay. Prior JP direct/hub and EX hub restart results stand in their documented scopes.

Disposition: ready for experimental merge with defaults off. Follow-up qualification: native Windows EX/JP, actual Windows private ACLs and timing, full rendered EX/JP playthrough and lifecycle, arbitrary staggered startup, release/default enablement, and GUI readiness indicators. No changes to production communication logic in this final review.
