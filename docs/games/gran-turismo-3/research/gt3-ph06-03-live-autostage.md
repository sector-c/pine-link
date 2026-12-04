# PH-06.03 live owned-player auto-staging qualification

**Result: PASS** (2026-11-28). Two original GT3 USA v1.10 disposable Linux PCSX2 VMs and one persistent PiNE.LINK HubManager.

This run armed `OwnedAutoStager` for exactly two configured endpoints **before** launching the two authorized emulator processes. It then launched and explicitly registered the owned processes, let the hub discover their PINE sockets and select the exact GT3 protocol, and used normal PCSX2 pause inputs when original native safe initial memory signatures appeared. The auto-stager automatically waited for repeated paused identity evidence and invoked the existing staged-installation API. The test driver did not call `staging.stage()`.

**Observed:** correct GT3 protocol selected; `PAUSE 1`, `PAUSE 2`; two independent `session_started` events; intermediate watch state staged(1), pending(1); final `AUTOSTAGE ... staged(2), pending(0)`; `LIVE_AUTOSTAGE_PASS 2` with pinned process/token identities. Final cleanup reported `allEmulatorsExited True hubCleanupFailed False`, and no emulator remained alive. This was not a native two-peer cohort attachment or a linked race.

The screenshot `staged-two-consoles.png` shows the two paused PCSX2 windows. Both are black because this test intentionally pauses before game menu rendering; the actual staging proof is the PINE/native lease log, not screenshot colors. This test used the new **Python API**. The `autostage ... CONFIRM` launcher command was separately exercised by unit tests, not interactive stdin in this live run.

**Not qualified:** adoption of unowned or external emulator processes (deliberately prohibited); automatic emulator launching/pausing and GUI flow; third-node auto-staging in an already-running race (covered in simulation only); full linked race results, independent `RACE_EVENT_END` detection, post-PFIS topology change, same-cohort second-race play and graceful emulator shutdown.

Run log SHA-256: df29a25a23830fc477aaf02f901b0db8ffade5bb53e008958f548384eb68df84