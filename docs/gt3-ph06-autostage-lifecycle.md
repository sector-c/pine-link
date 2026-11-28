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

## PH-06.05 result candidates and graceful resident shutdown

Read-only `result-probe` is available for a current resident driver cohort during fresh frame exchange. All 26 static result-state anchors matched the original CORE; the diagnostic rejects menu/control-only evidence and never authorizes completion or membership. Two stock PCSX2 resident consoles exited normally with no forced slots after disposal-only PINE transport release. Normal finish, result-event observation, deterministic link entry, active-race shutdown and post-PFIS topology changes remain open. See [qualification report](../reports/gt3-ph06-results-shutdown-live.md).

## PH-06.06 active race result probe and disposal

A second normal i.LINK entry recovered the quiet initial transition. Actual Compete/Compete driving yielded three positive live result-object probes on both consoles and clean exit codes (0,0) on quit during active PFIS. The optional `--observe-results` diagnostic and quiet-link advisory pass offline regressions; they do not declare race completion or authorize membership and have not yet been live-tested. Normal finish and post-PFIS migration remain open. See [live report](../reports/gt3-ph06-functional-blockers-live.md).


## Initial resident handoff: READY TO RESUME

After staging both paused consoles, issue `connect 1 2`. Keep every VM paused until the launcher publishes `RESUME READY TO RESUME`. `RESUME INITIALIZING` means the lease has transferred but the resident host has not finished attachment. The new `resume-status` command and ordinary `status` report the current handoff; `Gt3Staging.resume_status()` exposes the same structured owner-thread state for a future GUI. The owner loop publishes changes automatically.

Readiness requires successful resident attachment, the original host generation, current owned leases and fresh exact-revision paused VM metadata. It does not wait for native workers: those start after resume and native link entry. Once any resume is observed, subsequent pause does not re-arm initial readiness. Reset, lost ownership or invalid observation revoke the signal; a completed topology replacement makes it not applicable. The operator still resumes the original emulators normally; this indicator cannot intercept PCSX2's pause hotkey. The existing native guard still rejects premature resume. No change to membership admission or race-completion policy.

Two-console Linux live handoff passed: INITIALIZING -> READY TO RESUME -> RESUMED, then four genuine PFIM completions with both native workers ready and graceful quit (0,0). The full regression suite passed (683 passed, nine skipped). See [handoff qualification](../reports/gt3-ph06-ready-to-resume-live.md).

## PH-06.08 live periodic observation

The quiet link-entry advisory and periodic race-object candidates now have positive live evidence, including cancellation without false completion. The separate native control queue inspector is a bounded read-only research tool with live pre-frame samples. The first trial reproduced asymmetric role waiting in both directions; the second reached racing after normal retry and simultaneous confirmation. Deterministic entry, genuine finish/results and post-frame membership remain open. See [role and observer qualification](../reports/gt3-ph06-role-and-observer-live.md).
