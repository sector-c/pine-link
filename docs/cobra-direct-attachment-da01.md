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
