# PH-06 experimental automatic staging and race diagnostics

This branch adds opt-in, one-shot staging of a launcher-owned disposable process.
Use `launch N`, `autostage N CONFIRM`, and navigate to Arcade Mode and pause the VM before entering i.LINK. The request waits up to 120 seconds for owned paused discovery. A reserved, pinned VM must pass two fresh Arcade/pre-link observations before the existing native installer runs. The pinned evidence window is bounded to 30 seconds. `status` shows staging lease state; `autostage status` shows request state. Cohort connection and membership changes remain explicit. No automatic emulator pause or navigation is attempted.

The menu monitor now reports frame exchange, unresolved frame history, and repeated unanimous menu-return evidence. It never claims a completed race. Native `ResultLinkBattle::goal`, `update`, and `waitEnd` in the [reference source](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/game/menu/records/T191_result_link_battle.cpp) distinguish first goal, result-board completion and the race-end event. The exact USA 1.10 live object mapping and role-specific behavior remain unverified.

## Qualification gates

- Verify normal two-player finish and results, compare both screens and native event evidence.
- Contrast normal finish against cancellation, disconnection, mixed pages and missing observations.
- Verify same-process reentry and a second completed race, with the original pinned connections.
- Only separately qualify native drain and post-PFIS membership replacement after that. Do not clear the historical PFIS lock to enable it.
- Live-test automatic staging, including wrong page, resume, reset, replacement and timeout. No live qualification is claimed by this branch.

## 2026-11-28 verification checkpoint

The complete Linux regression suite and offline guest-build workflow passed. Two stock disposable GT3 instances demonstrated explicitly armed automatic staging, resident attachment, native PFIM control and pre-race menu reentry. Role negotiation did not reach race entry in this run; the results and post-race gates remain open. See [verification report](../reports/gt3-ph06-autostage-live.md).

## Live race retry

Both automatically staged stock GT3 consoles negotiated Compete/Compete after native menu recovery and entered Super Speedway. Live PFIS activity, cancellation without false completion, and repeat entry into a second race in the same resident session were observed. Normal finish, results and post-PFIS membership remain unqualified. See [live race retry](../reports/gt3-ph06-race-reentry-live.md).
