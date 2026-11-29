# Cobra EX Pair Play: original Cyberwolf boss defeat and Area 2 live qualification

**2026-11-29 UTC (2026-11-28 Phoenix)** | [experimental original phase-89 barrier PR #24](https://github.com/sector-c/pine-link/pull/24) | [original black-screen issue #23](https://github.com/sector-c/pine-link/issues/23)

## Outcome: original EX Linux research gameplay gate PASSED

The exact original-source phase-89 barrier has now survived **2,896.53 seconds** of uninterrupted native link traffic with **two stock Linux PCSX2x6 v0.2.22 EX** emulator processes started from cold boot. Pair Play worked on independent, copy-only Cobra PCB1 and Lady PCB2 profiles with separate SRAM/dongles and a shared original, unmodified read-only CHD. Original native coin, pedal and gun controls played through **all of Story 1 Area 1**; after defeating Cyberwolf, **both original screens showed `AREA 1 CLEAR`** with independent area scores **710 Cobra / 17,910 Lady** (the scores were reduced/reset through ordinary Continue events earlier in the boss encounter). Original post-boss cinematic and loading completed; then both cabinets independently rendered the **exterior elevator/tower and new enemies in active Story 1 Area 2**, retaining original separate HUDs and score (Lady reached **18,210** after entry). Lady's intermediate native `WAIT` screen cleared; the two-camera active stage was verified before explicit operator stop.

The first original phase-89 barrier held at t=**90.746** s and released original source packets at t=**90.785** s; independent first original PCB1 / PCB2 announcements were observed at 90.785 / 90.784 s. No game or phase/score writes, game-code patches, savestates, X11 guest stepping or emulator modifications. Only the **host input controller** was replaced live during the session, with screenshot-guided ordinary native pedal/gun actions and six longer continuous Psycho-Gun hold/sweep/release bursts in the Cyberwolf final phase. Game guest processors and the relay were never paused or restarted. This test exceeds prior two short post-restart gameplay demonstrations.

## Original-packet trace and resource evidence

| Metric | Observed |
|---|---:|
| Original network publications | 131,096 |
| Matching native dispatch receipt events | 130,922 |
| Expired host observations | 173 |
| Sampled mode3 on **both** cabinets | 28,318 / 28,347 samples |
| Sampled both original active network state bases `0x600/0x700` | 26,628 samples |
| Phase89 original-packet gate waits / releases | 1 / 1 |
| Native Game Over / Continue restored only by original controls | Yes, both |
| New cgroup OOM kills | 0 |
| Original protected game, SRAM, dongle and settings file changes | 0 |
| Emulator process exit codes | 0 / 0 |
| Full available local source tree unit tests | 791 passed, 14 Windows-only skipped, 0 failed (805 discovered) |

Native state bases temporarily return to `0x200/0x300` around scene changes, while the original link **mode remains 3**. One native state sampling window recorded a mixed `0x600/0x300` state for 34 samples, but no persistent black-screen handoff remained; original separate views and active Area 2 combat were visually verified afterwards. These counters do not constitute exact guest-frame lockstep or full remote damage-equivalence proof.

Container memory approached its 4 GiB allowance including reclaimable file cache, with independently watched non-cache usage peaking at **3,290,935,296 B**, relay sampled RSS around **95 MiB**, and `oom_kill` staying at the same pre-existing value **1**. The original input-parent telemetry had a gap while that **host input driver only** was suspended for live input-controller replacement. Avoid implying full wall-to-wall per-process measurements.

## Qualification limit and outstanding cleanup

**Known issue:** After the live Area 2 success flag, the relay failed to exit within the harness's 12-second SIGINT grace and was later terminated via SIGTERM, relay exit **-15**, with no final `summary` event. That is a **post-success teardown defect**, not proof of gameplay failure. Both emulator processes exited 0 and original assets remain unchanged. Track this as [P1 issue #25](https://github.com/sector-c/pine-link/issues/25). Do not call shutdown clean for the relay.

This qualifies **merging the opt-in original EX research barrier into `main` only**. It does NOT qualify a default-on production relay, native Windows Cabinet Manager, original JP revision, the separate draft CBRLOAD-free setup PR #22, full Area 2, other games, untested fault/cancellation paths, or public release. The new barrier remains disabled without `COBRA_EXPERIMENT_PHASE89_BARRIER=1`.

The privately delivered test evidence bundle contains paired original screenshots for the boss, `AREA 1 CLEAR`, the temporary Area 2 `WAIT`, and both active Area 2 views; scalar trace `AUDIT.json`, memory telemetry, hash inventories and regression logs. **Do not commit proprietary raw original-game payload traces, game files, savestates or dongles.**