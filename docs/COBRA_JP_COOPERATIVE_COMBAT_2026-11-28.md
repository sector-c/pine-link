# JP cooperative Story 1 achieved (2026-11-28 UTC)

**Gameplay milestone passed; contributor preview, not production release candidate.** Native original-scheduler, paused game-layer relay, original game files unchanged.

## Recovery and live controls

Recovered paired v13 checkpoint 1800 at native packet counters 4146/4146 (first both state 0x600 at accepted pair 1720). This followed historical delayed Lady role restoration at 260 pairs in v11. It does not isolate necessity of that timing. v15 restored v13 pair after normal boot, reached Story 1 title and opening cinematic; saved pair 600 at 4746/4746. The v15 trace contains 641 accepted pairs before operator shutdown (600 is the last saved pair).

New v16 restored v15 pair600 in fresh stock PCSX2X6 0.2.22 Linux, original JP dongle, independently prepared SRAM, original scheduler. Exact strict published FrameRelay blob a3dbde13da3813d9ab5a2e116011b6d43abec2d2. Combined pedal/trigger input at pair65, release101. Screens went black and remained black through pair600, counters 5346/5346. 1200 receipts matched. Source lengths 22–26/22. This is a failed gameplay transition, not evidence of transport loss.

New v17 restored earlier v13 checkpoint1800 in fresh independent stock JP VMs after normal boot (ACJV::START and generic GunCon2 marker present; Set Param and FMV started not independently observed). Same strict relay and bounded pending-only frame controller. No mid-cinematic restore. Both displayed Story 1 Area 1 and the native shoot-to-skip prompt at approximately pair750; no inputs until both prompts had been observed. Paired save at 800. Trigger only on both at pair853, release873. Brief black transition, then at pair1000 actual gameplay HUD and native WAIT on PCB1. By pair1050 both screens show opposite 1P/2P labels and distinct views of the shared casino scene. This is actual cooperative play, not tutorial.

Cobra-only Q pedal and targeted trigger at pair1148–1170 and trigger pulses at 1246–1254,1263–1272. Screens at pair1300: Cobra900, Lady0, lives9/9, timers37.90/37.91. Then Cobra Q released; Lady Q and targeted trigger at1414, releases1424/1443, second trigger1434. At pair1450 scores900/500, lives9/9, timers35.40/35.41. Final screens scores900/500, lives9/9, timers32.90/32.91. Actual independent input/scoring and distinct linked views established. No forced score, selection, actor or mode writes; relay substitutes transport completion flags and inherits manually restored Lady role bit. No claim of remote enemy-damage propagation or area clear.

## Independent trace audit

| Trial | Pairs | Native receipts | Counters before → after | Source lengths | Result |
|---|---:|---:|---|---|---|
| v16 | 600 | 1200 | 4746/4746 → 5346/5346 | 22–26 / 22 | black transition |
| v17 | 1600 | 3200 | 4146/4146 → 5746/5746 | 16–392 / 16–292 | actual cooperative combat |

For v17: state0x600 both throughout, mode3, native good count32, 1600 expected and1600 preceding sequence relations, no other. All recorded payload hashes, receipt relations and counter continuity independently verified using tools/verify_cobra_trace.py. Equal native packet counters do not prove exact guest-frame synchronization.

The comparison changed restoration point and skip timing/input combination; cause of earlier black transition is not uniquely established. Both v16 and v17 used stock scheduler, no mailbox adapter and paused stepping. v17 used bounded private harness; an additional portable contributor helper research/cobra_frame_session.py factors the policy and adds focus/trace checks. Its unit tests and isolated Xvfb key delivery/focus rejection passed, but exact new CLI has not been run end-to-end on a live Cobra pair. Treat it as research only. Optional python-xlib dependency is limited to the explicit X11 research helper.

## Preservation and tests

Private archive CTA-JP-Cooperative-Combat-v001.zip, 121106939 bytes, SHA256 eb29b878b5e60340473e3bdf603b5d3a3bc81121a989ab168538f4b70b916e22; 29 payload files verified after reopening. Includes v17 paired saves at800/1200/1600, both live traces, harnesses, screenshots and test logs. Save states contain runtime memory, not for public redistribution. New combat checkpoint pairs not yet independently cold restored. v17 trace SHA256 69ab8b67af32d5ef5028e2854b97191acbe28a8f475806912aaa3939ed356b25. Both VMs exited0; original SRAM, both original dongles and shared read-only CHD hashes match original inventory.

Local strict feature snapshot 190/190 unit tests passed (178 baseline plus five trace-audit and seven research-driver tests). Exact new source/test blobs matched remote: trace audit 0f67070210a25c744c90e70f7c449126177706f2, tests d5507da8d975f97531251d214cb1cc99ae130223, driver 3ede1a7de62724557c1304ec1332f6b7a064950b, tests 19908e7f2d6ac90406c31f0a0ea81823d676dc9e. Main has advanced separately (Silent Scope 2 changes included); no merged-base suite run.

## Release gate

EX historical co-op and JP new co-op proven at paused-frame research level. This is sufficient for contributor review, not a real-time playable release. Next: independently cold restore paired combat, verify full area/transition, preserve native parser receipt and frame relationship while removing frame-step dependency, solve automatic role setup, qualify fault recovery/Windows/LAN, reconcile latest main, rerun full suite. No automatic writable Cobra protocol, public game files, release tag or merge.
