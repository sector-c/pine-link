# GT3 live persistent-hub 2 → 3 → 2 qualification

**Date:** November 28, 2026. **Result:** PASS for the controlled, paused, control-only, pre-PFIS GT3 topology transition.

## Environment and boundary

Three independently owned, unmodified GT3 USA v1.10 VMs (PBPX-95503, CRC 8AA991B0) on Linux PCSX2, with distinct private profiles/PINE sockets. One continuously running PiNE.LINK HubManager and a managed resident native callback host. The original surviving process IDs during this run were 24645 and 24655; the third, 24748, was retired on shrink.

Native page observations and native drain measurements were read-only; normal controller/emulator inputs were used to navigate and pause. Explicit operator-confirmed, pre-PFIS native transition machinery performed the actual topology change.

The ordinary Arcade boundary was verified independently on both original GT3 screens: ar/top, exited=0, decided=0, live layout. The qualifying *native control handoff* is different: all current members paused at ar/top, exited=0, decided=1 with a live owner/layout, valid original revision, two fresh consistent observations, control-only native history and no PFIS history. A separate stable-link-arming counter records this precise state, not a generic Arcade candidate. The independent native drain preflight remains mandatory.

## Live results

| Check | Evidence | Outcome |
| --- | --- | --- |
| Original Arcade | Both original screens and page records matched ar/top | PASS |
| Initial control boundary | Two original workers ready, fully retired PFIM, no PFIS | PASS |
| Live growth | Native and persistent hub changed from 2 to 3 without a new hub session; survivor leases and original PIDs unchanged | PASS |
| Growth acknowledgement | Third guest entered i.LINK normally; all three workers ready and new native topology acknowledged | PASS |
| Shrink preflight | All three paused at link-arming state; each native PFIM requests/completions 2/2, PFIS 0; host idle and _check_used accepted | PASS |
| Live shrink | Native and persistent hub changed from 3 to 2; third guest exited, its lease was released | PASS |
| Shrink acknowledgement | Both original guest workers acknowledged the restored two-node topology | PASS |
| Supervised cleanup | Hub stayed open after cohort disposal, cleanup_failed=False; all owned processes were later terminated | PASS |

The test first proved the safety gate's *negative* behavior: an early handoff where a page was exiting, or where the newly added guest had unretired native PFIM history, was rejected. The complete test succeeded only when all three workers had consumed STATUS and completed their control requests. No native drain test was bypassed.

## Retained evidence

The conversation's PH06-resize-qualification-shrink3 bundle contains run.log, verification.json, regression.log, REPORT.md, arcade-running.png, early-paused.png, growth-result.png and shrink-result.png. Game ISO and BIOS files were not committed.

- Full run.log SHA-256: c8a2d1df1ce0a77f07bdfe7434c2fe433b84154361cf93e8b991552742001db5.
- Reconstructed Linux regression: 456/456 passing, zero reported failures; log SHA-256 fc6dfc0804b41285ba9768af06682a058c4d4549845fd8e947a23ad211c55d9b. This was not a full current-main GitHub Actions CI run.
- Exact terminal markers: GROW_COMMIT 3 same_session True old_tokens_stable True; GROW_ACKNOWLEDGED True pids_originals True; SHRINK_NATIVE_DRAIN_SUCCESS 1; SHRINK_COMMIT 2 same_session True third_exited -9; SHRINK_ACKNOWLEDGED True nodes 2 survivor_pids True; FULL_232_RESULT True True; HUB_STILL_OPEN True False; FINAL True [-9,-9,-9,0,0,0].
- Disposal used forced emulator process termination (exit code -9); X servers exited with code 0. Graceful emulator exit is not qualified.

## Exact scope

This proves an operator-confirmed, paused, native-used pre-PFIS 2 → 3 → 2 through the persistent hub, with native guest acknowledgement. It does **not** prove post-race/post-PFIS reentry, automatic admissions, mid-race changes, network transport-loss restoration, a complete race/results cycle, graceful shutdown or generalized multi-revision/Windows production readiness. Those gates remain open.
