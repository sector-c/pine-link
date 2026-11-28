# Managed GT3 live driving, race exit and two-driver race start

2026-11-28. Stock Linux PCSX2 2.9.129; original GT3 USA 1.10; two independent disposable local VM profiles. Research-only. This extends the previous managed-installer attachment report and does not replace the earlier private-harness two-driver driving evidence.

The actual committed ManagedGt3Installation and FullResidentHost were used with the reconciled PINE batch API and unchanged relay/session-key implementation. Local Git blob hashes of the six main exercised source files match the branch at ab4a4c52ee8df7af9038b487d4835b6a54c9cb21. The launcher handled normal emulator startup, native controller keyboard input and read-only observations; no fabricated race frames or gameplay state writes. No product source changes were needed for this test. Prior 316-test local regression remains applicable to the unchanged code; not a new CI run.

## Trials

- Initial bounded five-minute trial: both console IDs appeared, native course and vehicle selection advanced, both VMs entered the race transition. 33 published PFIS completions (16/17), no failures, futures or cancellations, before deadline; no on-track driving screenshot.
- Fresh seven-minute retry: both peers passed installer preflight, native driver startup, topology discovery. A native role selection resulted in one Compete and one Broadcast console. Super Speedway loaded, the Compete driver's Altezza RS200 reached 35 mph with a 6.800-second lap timer; the other VM displayed the original spectator camera. At the driving checkpoint 978/977 PFIS completions were published and native sequence observations were 978/977.
- Native Start returned the first race to course selection and native Triangle returned both to i.LINK settings. Both selected Compete through the native UI, independently selected Super Speedway/Class C/Altezza, and reached separate native driver HUDs on the grid (2nd and 1st). The second race reset and advanced both native sequence counters; the same resident host and VM processes were used throughout the exit/reentry. Deadline reached during pre-start sequence before independent motion or a completed race could be demonstrated in this second race.

## Final recorded retry counters

| Metric | Peer 0 | Peer 1 |
|---|---:|---:|
| PFIM completions | 3082 | 3021 |
| PFIS completions (both race sessions) | 1874 | 1873 |
| Native sequence after second race load | 131 | 130 |
| Native node count / mask | 2 / 3 | 2 / 3 |
| PFIS failed / future / cancelled | 0 / 0 / 0 | 0 / 0 / 0 |

9850 total published RPC completions, 3747 PFIS completions, 1515 callback publications, 14603 polls, topology generation 3. These are sampled counters, not proof of every individual reply being consumed; advancing native sequence and rendered gameplay provide independent corroboration. Both workers remained ready. No OOM kills. The managed supervisor verified both disposable emulator processes exited before host detach; both needed SIGKILL fallback (exit -9), no native hot free. Graceful shutdown and independent two-driver movement through the managed path remain unqualified.

## Evidence retained locally

- managed-race-first.log SHA-256 d038203687fdb378632ca1a814f947538335c8bd864f2d52b4114416095ca5ab
- managed-race-retry.log SHA-256 a1fc0ddbbc505e6485803911e435076efb1bc11257244eb3e7dfaac38af84cd5
- GT3-managed-driving-broadcast.png SHA-256 b639a944b9a4cec8172492a689492822d3d462eb15818ddd0ef13cf1ded1ce04
- GT3-managed-two-driver-grid.png SHA-256 b6caea05b00b0f27092c79ca1aa31edf0cb8caedca24f7d66b985017ada0e298

No proprietary game assets, firmware, emulator binaries or screenshots committed. Next: sustained independent Compete/Compete driving with a full race finish and matching results, graceful shutdown/relaunch qualification, integrated branch CI and experimental protocol opt-in. Registry remains disabled.
