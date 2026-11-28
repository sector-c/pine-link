# PiNE.LINK PH-06.03: owned-player auto-staging, result candidates, post-frame return

Date: November 28, 2026. Tested in the reconstructed Linux repository checkout `/tmp/ph06-monitor`.

## Implemented

**Explicitly approved owned-player automatic staging:** `hub/gt3_autostage.py` adds an owner-thread observer for selected launcher-owned PS2 slots. The command `autostage N... CONFIRM` arms an allowlist. `autostage status` and `autostage cancel` are read-only/cancel controls. No request is armed by default. The existing hub discovers the protocol, emulator state and pinned process generation; the auto-stager watches for two distinct consistent paused observations of the exact GT3 USA v1.10 revision, then calls the existing independent `Gt3Staging.stage()` preflight once. It does not launch a process, pause a process, adopt a foreign process, join a native cohort, resize topology, or bypass the queued membership acknowledgement gate. Failed installation/generation loss stops that watch rather than retrying on the same generation.

**Read-only race/results/return telemetry:** `hub/gt3_race_lifecycle.py` consumes the current native menu/phase snapshots. It keeps PFIS history latched, distinguishes frame exchange from completed racing, and detects a stable return to original Arcade or mixed wait/course pages only when there are **two distinct fresh sampled menus** and no newly advancing frame request. The resulting `same_cohort_return` is informational: it is not topology admission, not evidence of completion, and does not reset the host or allow post-PFIS membership changes. `race status` exposes the record to the launcher.

**Concrete link-result research probe:** `research/gt3/result_observe.py` uses the decompiled `ResultLinkBattle` layout as a read-only, caller-addressed candidate sampler. It checks a proposed vtable, pinned exact-revision connection, stable layout fields, first-goal status and the ResultBoard timer. The candidate dynamic object address has **not** been verified live. The probe explicitly returns `end_event=False`; it does not infer `RACE_EVENT_END`, final results or a successfully completed race. A live-validated result-object pointer and independent native event-queue signal are required before upgrading this to verified race completion. This probe is **not** enabled in the normal launcher.

## Verification

- Reconstructed full unit suite: **503/503 tests passed**, up from 475 before PH-06.03; no duplicates included. Log `PH06-03-regression.log`, SHA-256 `ab57ee2d1714b7ee6315a3f11a42db00a8f00f93bfa948485c1b93b16a5e2314`.
- New tests: 9 auto-stage ownership/safety tests, 12 race lifecycle tests, 6 result-probe tests, 1 integrated post-PFIS reentry/denial test. Existing launcher test was expanded to check new commands.
- Historical original-game menu-log replay: 271 `OBS` samples, including 6 mixed waiting/course observations and 11 returned Arcade observations with session sequence still 2042. This supports **menu navigation correlation only**. The log does not carry the per-sample PFIS counters and independent results signal necessary to prove completion or authorize reentry.
- No **new** three-PCSX2 live auto-stage or completed race test was performed for PH-06.03. Earlier live 2→3→2 verification applies to the separately completed PH-06.02 queued membership workflow.

## Remaining PH-06 gates

1. Qualify a live independently addressed `ResultLinkBattle` object and the separate `RACE_EVENT_END` signal on a race that finishes normally. Confirm a genuine results screen and compare against intentional cancellation.
2. Demonstrate a same-cohort **second race** after the first results screen or intentional exit, with the original emulators and native host retained and new PFIS progressing.
3. Live-test the new `autostage` command with fresh emulator processes and GUI/CLI controls, then evaluate opt-in discovery for newly launched owned nodes. Genuine external-process auto-adoption remains disabled.
4. Post-PFIS topology resizing and mid-race hot-join remain prohibited until a separately proven native drain/reset/reentry sequence exists.

## Reference research

The original GT3 decomp describes `ResultLinkBattle` in `core/include/game/menu/records/T191_result_link_battle.h`, its `start`, `goal`, `update` and `waitEnd` methods in `core/src/game/menu/records/T191_result_link_battle.cpp`, and the `ResultBoard` fields in `core/include/game/menu/records/T200_result_board.h`. These are **static reference candidates**, not yet runtime-address-validated in our specific GT3 v1.10 execution.
A subsequent two-console original GT3 live auto-stage passed, with full evidence in [live qualification](gt3-ph06-03-live-autostage.md). The full race/results cycle remains pending.
