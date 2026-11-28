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
