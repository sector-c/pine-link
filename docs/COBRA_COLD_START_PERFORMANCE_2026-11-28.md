# Cold-start and continuous performance qualification — 2026-11-28 UTC

Stock PCSX2X6 0.2.22 Linux, original EX/JP code, local PINE transport. New revision-aware batched source observation reduces separate IPC calls while preserving repeated body reads and state comparisons. No custom emulator, no F10 or per-frame pauses. X11 used for display and test input; JP combat uses one setup pause for restore. Independent prepared SRAM and disposable profiles. Four CPU cores quota, no exposed hardware GPU. Original SRAM, dongles, ELF and CHD hashes match prior inventory.

## Results

| Experiment | Duration | Clock-verified receipts | Ambiguous | Expired | Native cycles/s PCB1/2 |
|---|---:|---:|---:|---:|---|
| EX unlinked null baseline | 12.06 s | — | — | — | 59.12/59.21 |
| EX cold null relay v3 | 30.00 s | 3584 | 0 | 1 | 59.90/59.90 |
| EX cold software rendered relay v4 | 150.00 s | 17032 | 5 | 19 | 57.87/57.88 |
| JP restored rendered combat v4 | 25.00 s | 1628 | 2 | 0 | 32.33/32.20 |

Two pending publications at end of each successful relay trial excluded. Native cycles are not guaranteed serialized guest frames; rates calculated between first and last verified mode3 receipt. Null EX near nominal 59.94, rendered EX approximately 96.6% nominal across attract/menu/tutorial/intro; actual rendered JP cooperative combat approximately 54%, final UI speed 48%/51%. Full-speed actual co-op remains unqualified.

## Cold-start handshake
EX first fresh-boot trial initialized flags/mirror automatically, but old receipt criterion incorrectly required completed command body during mode2; no verified receipts. Next trial stopped before writing at initial skew52 outside old bound30. Original EX mode2 routine 0x1d2240 calls receive, increments good at 0x1d2268, changes mode at 0x1d2280 and dispatches at 0x1d2294 after 32 consecutive valid headers. JP equivalents 0x1d2380, 0x1d23a8, 0x1d23c0, 0x1d23d4. Mode2 handshake cursor RX+7, not full-body terminator. Corrected candidate verifies handshake good increment independently from dispatch.

Guarded startup fixture waits for both stock role selectors, inactive native worker, exact scheduler and fingerprints, pristine mode2/state0x201/flags1/good0/empty RX and cursor reset, mirror0, native length55 and counters>=250; one-time mirror0/1 and flags0x61/0x69 writes, then readback. No game selection, instruction, score or clock writes. Initial skew <=120; first follower handshake permits 120, thereafter 30. These limits are empirical, not hardware protocol constants. V3 init counters430/405; mode3 observed after0.511/1.085s, 86 verified handshakes,3498 verified dispatches, eight follower rebases. V4 init441/405; mode3 after0.762/0.859s; 71 handshakes,16961 verified dispatches,200 native follower rebases. Both completed without restore or pause, and no manual timing alignment. Only EX cold link demonstrated. Startup fixture not an automatic production launcher.

## EX and JP gameplay boundaries
EX rendered pair linked throughout 150s; coin/pedal and trigger inputs delivered, both player-count screens still had native two-player unavailable message. Both advanced through tutorial into Story1 title/intro, but remained communication state0x200/300 and co-op not demonstrated. Do not count separate single-player progression as multiplayer. Earlier paused EX co-op remains historical positive control. Prior successful delayed Lady role assignment differs from current early initialization; causality unresolved.
JP normal boot before paired checkpoint1200 restoration, counters5346, mirrors0/1, existing flags. Both scored independently (Cobra900/Lady500), nine lives each, final timers26.11/25.58, distinct combat views. 1630 matching dispatches,1628 clock-verified,117 follower clock corrections. No per-frame stepping. No full area clear or remote damage proof. JP cold boot not tested in this turn.

## Code and evidence
research/cobra_live_profile.py (blob aff4b20a1fad199369fcd9ff0bf24042f6b02228), research/cobra_continuous_ex_jp_candidate.py (adapted import/docstring, unused imports removed relative to exact live fixture). Both remain unregistered research. Exact live scripts, trace auditor, seven passing focused map/snapshot/cold-plan tests, and logs are in private archive Cobra-Cold-Start-Performance-Evidence-v001.zip, 11084244 bytes, SHA256 fb88d7b84c8e41a62081f83efa8054886762c2d41476ad140f421c1638472aa4, 60 payloads hash-verified. Archive contains raw runtime traces/screenshots; no original binaries or save states. Separate old local feature snapshot (not current remote) passed158 tests; latest main plus candidate suite not run. Auditor checks framing/hash, sequence/ACK, cursor, repeat and clock classification; trace lacks pre-publication good field so independent audit cannot verify good delta; candidate checks it live. Neither confirms atomic guest buffer ownership; check-to-write race remains. Clock-ambiguous matches counted separately and can permit bounded repeats. Both emulator pairs stopped, but harness termination returned -6, not clean exit; shutdown path not qualified. No merge or production registration.

Next discriminating gate: compare EX's actual eligibility state against historical cooperative reference, including delayed role assignment versus early native clock mirror. Repeat on JP cold boot; qualify hardware-rendered actual combat at full speed and safe lifecycle. No new transport design required for this next test.
