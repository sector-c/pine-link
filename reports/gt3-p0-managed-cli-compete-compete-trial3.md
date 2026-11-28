# GT3 P0 issue #15 — managed CLI cold trial 3 (2026-11-28)

Frozen source ZIP b246a7ea041181066a66edf1c479ae54f67dbd80, runtime source candidate a2e0ef5 unchanged. Restored supplied multipart archives and extracted stock Linux PCSX2 v2.9.129 and original GT3 USA 1.10. Separate fresh disposable profiles, local private sockets, Xvfb :99, software rendering, null audio, patches and game fixes disabled. Exact PINE identity pbpx-95503 / 8aa991b0 / 1.10 verified on both processes. Actual top-level persistent launcher with --experimental-first-pfim-topology, not a test harness. No manual guest state writes beyond the normal managed installer.

## First entry
- Both independent VMs paused in Arcade; normal autostage 1/2 CONFIRM and connect 1 2; resident READY TO RESUME session 3.
- Window 1 entered before window 2 (deliberately staggered, timing not precisely instrumented). Both reached native i.LINK Battle Settings on first attempt, distinct console IDs 2/1. No reset or reentry.
- Two genuine first PFIM held, two native topology-ready releases, zero fallback gate timeouts; topology generation 0, both workers ready.

## Compete/Compete role and driving
Both windows selected Compete before the successful confirmation. Several keyboard confirmation attempts did not visibly advance the UI before window 1's successful press triggered the countdown on window 2. The initial X11 helper used a short focus settle and key press; delivered guest input was not independently measured. Cause (input delivery vs native role barrier) remains unknown. No link reset/reentry was used. Both reached course selection, then independently selected Super Speedway, Class C, Altezza RS200 / SLK 230 Kompressor, Automatic and Racing. Both original games reached distinct driver HUDs. First player accelerated to 38 mph while second remained at 0 mph. First then braked, second accelerated to 44 mph while first remained stopped. Other car visible on opposite view. Sequential joined screenshots (not simultaneous frame captures) retained. No complete race/results claim.

| Last retained status | Peer 0 | Peer 1 |
| --- | ---: | ---: |
| PFIS requests/completions | 2351/2351 | 2352/2352 |
| PFIS frames submitted | 2351 | 2352 |
| PFIS failure/future/cancelled replies | 0/0/0 | 0/0/0 |
| RPC timeouts | 0 | 0 |
| Native worker ready | true | true |

Generation zero, two gate waits and two ready releases, zero gate timeouts. Normal quit caused both emulators to report graceful shutdown and all three processes disappeared. Exit statuses were not captured; do not claim verified exit(0,0). No OOM kills.

## Qualification and retained artifacts

Local full regression: 709 passed, 9 skipped, 191 subtests passed; eight focused P0 tests separately passed. No runtime changes. Evidence ZIP GT3-P0-managed-launcher-trial3-evidence.zip SHA-256 6651b06db27726253fea76f94680d381a0f4354434f124f684e6f2f74178ef66 contains raw launcher log, regression transcript, sequential screenshots, helper scripts and runtime verification (no ISO, BIOS, emulator executable or memory cards). Not a complete raw input-event log.

**First-entry correction: 3/3 managed cold trials reached settings without reset or retry. Genuine managed two-driver gameplay now demonstrated. Strict end-to-end acceptance of trial 3 is inconclusive due to repeated confirmation input; prior two accepted candidates remain historical, do not claim an uninterrupted 3/20 streak.** Next qualification must instrument ordinary controller delivery and preserve all attempts. Need clean Compete/Compete pass, remaining consecutive cold trials, adverse timeout/reset, direct launcher and cancellation/reentry qualification. Keep candidate opt-in and issue open. No default enable or merge.
