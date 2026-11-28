# PH-07 — Fault recovery and isolation

Priority: high. Acceptance: a failed emulator may require its multiplayer session to restart, but it must not require restarting PiNE.LINK itself. PH-06 development is complete for the currently qualified scope; normal race completion, matching results and post-PFIS migration remain deferred qualification, not passed. Preserve the frame-history membership lock.

| Milestone | Initial checkpoint |
| --- | --- |
| PH-07.01 Isolate endpoint-level communication failures | Lease-loss attribution implemented; two live owned process crashes contained; unrelated session isolation simulated. Other communication faults pending live testing. |
| PH-07.02 Heartbeat monitoring | Pause-aware active native worker stall watchdog implemented and regression tested; live healthy heartbeat observed. |
| PH-07.03 Stalled RPC detection | Per-peer expiry counters implemented; existing bounded failure reply preserved; live missing-peer PFIS pending. |
| PH-07.04 Bounded communication timeouts | Absolute per-PINE-exchange deadline implemented, real local socket slow-reply regression; whole owner-loop budget and frozen VM test pending. |
| PH-07.05 Detect and invalidate corrupted sessions | Existing integrity checks plus irreversible abandonment; synthetic corrupted mailbox passed. |
| PH-07.06 Clean up abandoned callbacks and frame queues | Host-side terminal discard implemented, regression and two live pre-frame disposal checks passed. |
| PH-07.07 Safe session teardown without hub termination | Two live pre-frame crashes passed. |
| PH-07.08 Recover surviving consoles where native behavior permits | End affected GT3 cohort conservatively; no native running-survivor recovery claimed. |
| PH-07.09 Return faulted endpoints to discovery | Live passed: both slots returned offline and replacement pair detected under fresh generations. |
| PH-07.10 Repeated crash and reconnect testing | Five synthetic cycles and two live crashes with one replacement resident session passed. More fault types and active-frame crash qualification pending. |

The Linux managed GT3 two-player control-only configuration meets the acceptance principle in the tested crash/restart sequence. This is not full PH-07 acceptance across states, protocols or platforms. See [live report](../reports/gt3-ph07-fault-containment-live.md).

PH-08 is unified protocol architecture; PH-09 is configuration/UI; PH-10 is testing and qualification. Do not expand PH-07 into those features. Prioritize a live hung-emulator/communication-timeout trial and active-PFIS crash with safe cleanup, then investigate surviving native nodes only with a verified reset/drain boundary. Preserve quarantine if cleanup cannot be confirmed.

## Development handoff to PH-08

Development-complete for the tested session-restart recovery path. The acceptance principle is demonstrated by two native control-only process-crash trials with a replacement resident cohort on the same hub. Carry active-frame crash, frozen emulator, live heartbeat/RPC expiration, broader platform testing and native surviving-console recovery as explicit outstanding qualification or later recovery work; do not claim these passed. The conservative affected-session teardown, cleanup quarantine and PH-06 post-PFIS membership guard remain mandatory. PH-08 may proceed without weakening them. The research branch is unmerged.
