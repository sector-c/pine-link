# Research: Cobra EX original phase-89 Story 1 handshake barrier

**Status:** experimental, disabled by default; original EX only. Not the Windows Cabinet Manager, production PINE relay, or a public release claim. See [issue #23](https://github.com/sector-c/pine-link/issues/23) and [Cobra CBRLOAD-free preparation PR #22](https://github.com/sector-c/pine-link/pull/22).

## Failure mechanism

Two stock PCSX2x6 v0.2.22 Linux Cobra EX cabinets can reach original native two-player cooperation, Normal, and tutorial, but one starts Stage 1 while its peer remains black. Both keep PINE mode 3 and valid role bits. At the failure, the waiting guest advertises local phase decimal **89** with stale peer phase **86**. The active guest clears its original local cooperation record and starts the gameplay packet format without ever publishing an original phase-89 frame.

The original, privately inspected EX CBRLOAD game code confirms a phase-89 peer gate: `0x208acc–0x208ad4` sets local phase 89; `0x208b8c–0x208b9c` waits for peer phase >=89 from `0x75e6b8`. A received peer announcement can thus let one cabinet advance before its *own* phase-89 record has been transmitted. This is a specific native gameplay-phase race, not evidence of initial PCB role negotiation failure. Merely batching ordinary original frames did **not** solve it.

## Experimental relay behavior

Only for known original EX code and when `COBRA_EXPERIMENT_PHASE89_BARRIER=1`, the existing continuous *research* relay detects an original phase-89 cooperative TX frame and holds that frame until **both original source cabinets** have independently emitted phase-89 TX. The barrier validates original source and destination state, sequence, skew and receive ownership before sending both **original** frames (header last). It records scalar native phases read-only to the existing private trace and fails closed after 30 seconds if the second original producer never appears. No invented guest phase, scoreboard, message, savestate, per-frame stepping or executable modification. All non-barrier relay behavior remains as it was; without the environment opt-in, the special path and phase diagnostics are disabled.

This is not a general transaction layer. PINE command batches are not atomic and a further guest-state race, shutdown during partial delivery, missing producer, different game phase or packet format must be explicitly qualified before enabling in a managed launcher. Do not automatically retry stale endpoints or clear uncertain ownership markers.

## Live original EX evidence: two successive clean starts

| Qualification check | First run | New-process repeat |
|---|---|---|
| Original continuous EX relay duration | 165 s, exit 0 | 205 s, exit 0 |
| First original phase89 held | t=91.327 s | t=90.964 s |
| Both original phase89 released | t=91.398 s | t=91.048 s |
| Native active states | PCB1 0x600, PCB2 0x700 | PCB1 0x600, PCB2 0x700 |
| Rendered two different casino gameplay perspectives | PASS | PASS |
| Independent ordinary player input and native scores | Not tested | Cobra 600, Lady 500 |
| Both stock emulator exit codes | 0/0 | 0/0 |
| Original game/dongle/SRAM/INI bytes | Unchanged | Unchanged |
| Additional Linux cgroup OOM kills | None | None |

The offline trace auditor saw an original phase-89 TX packet from **each** source and zero samples of the earlier stuck game-phase pattern in both passing runs. Native mode remained 3. Both runs used private copy-only profiles, stock v0.2.22 PCSX2x6, original EX files, independent SRAM/dongles, software rendering, no save states or guest game/score writes. Xvfb only provided headless displays and native mapped controls, not game frame stepping. These initial two runs proved only the opening Story 1 combat; the subsequent independently audited 2,896-second EX cold-boot run **also defeated Cyberwolf, displayed AREA 1 CLEAR on both cabinets, and entered active Area 2 elevator-tower combat in two distinct original views**. See [the full-stage qualification](../../../reports/cobra-ex-area1-to-area2-qualification-2026-11-29.md). This does not qualify a full-speed playable release or a Windows managed launch.

To review prior original-game TX logs privately without exposing raw packet bytes:

    python tools/audit_cobra_story_handoff.py PATH_TO_PRIVATE_RELAY_JSONL

## Tests and remaining acceptance

The exact research source blob `47d26cc1474a28e74cde3f5a09b1ec04dbdcacf4` was tested on the original EX cold-boot pair through Area 1 boss clear and active Area 2. The local repository snapshot passed **805 discovered tests, 791 passed, 14 Windows-platform skips, zero failures** on 2026-11-29 UTC. GitHub Actions workflow results were not available at the time of the qualification; do not describe absent CI as green. Three new synthetic audit tests cover source/destination attribution and mismatch classification, but do **not** exhaustively validate the live barrier under every fault.

**Scoped merge eligibility:** The explicit user acceptance for Story 1 Area 1 boss clear and entry into Area 2 has been met for **original EX under Linux**, so this **opt-in, disabled-by-default research-only** change is eligible to merge into `main` without making the public Cabinet Manager route writable or declaring a production release. It is not automatic Cobra support.

**Still blocked for production:** Original JP phase layout parity, Windows native Cabinet Manager process ownership and gameplay, CBRLOAD-free prep PR #22's separate Windows qualification, repeat same persisted-profile restart, extra startup timings, missing counterpart/barrier timeout, partially published RX and cancellation, full-area 2 progression, and safe shutdown. During the successful full-stage test the relay needed SIGTERM after its 12-second SIGINT grace expired, tracked as [issue #25](https://github.com/sector-c/pine-link/issues/25). Raw original packet traces, game binaries, SRAM, dongles and CHD stay private.

## Reconstructed-profile cold-boot requalification (2026-11-29)

See [the subsequent native admission and phase-89 requalification](../../../reports/cobra-ex-cold-boot-admission-requalification-2026-11-29.md). Both fresh-profile EX cabinets accepted the right-hand cooperative card with native gun input; read-only selection diagnostics showed that the on-screen warning alone is not evidence of failed eligibility. The unchanged main research relay passed another 180-second dual-view gameplay trial with 17,431 native receipt events and zero sampled stuck phase-89 handoffs. The EX-only opt-in and remaining production gates are unchanged.
