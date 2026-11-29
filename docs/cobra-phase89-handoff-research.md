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

The offline trace auditor saw an original phase-89 TX packet from **each** source and zero samples of the earlier stuck game-phase pattern in both passing runs. Native mode remained 3. Both runs used private copy-only profiles, stock v0.2.22 PCSX2x6, original EX files, independent SRAM/dongles, software rendering, no save states or guest game/score writes. Xvfb only provided headless displays and native mapped controls, not game frame stepping. This evidence proves opening Story 1 combat in this research environment, **not** a full stage, full-speed playable release or a Windows managed launch.

To review prior original-game TX logs privately without exposing raw packet bytes:

    python tools/audit_cobra_story_handoff.py PATH_TO_PRIVATE_RELAY_JSONL

## Tests and remaining acceptance

25 existing Cobra continuous/protocol tests and 3 new synthetic trace-audit tests passed in the local Linux snapshot. The *exact* main candidate source blob includes the two original-file live experiment changes, except for gating read-only diagnostics to the opt-in flag when disabled. The full repository test matrix and additional **barrier** simulation tests (missing counterpart, partial RX publication, stale source/generation and cancellation/timeout) are required.

Remain on a draft PR, with NO merge to main, until original JP phase layout parity, Windows native Cabinet Manager relay ownership, repeat same-group persisted restarts, different entry timings, robust fault recovery, sustained independent two-view play and full stage transitions have been qualified. Keep original packet traces, game binaries, SRAM and dongles private.
