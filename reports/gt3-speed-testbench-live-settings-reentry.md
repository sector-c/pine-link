# Live GT3 speed-settings and cancellation/reentry experiment — 2026-11-29 UTC

Stock Linux PCSX2 2.9.129, original GT3 USA v1.10, actual --gt3-hub --experimental-first-pfim-topology --observe-results from supplied b246a7e source archive, distinct disposable profiles and private local sockets, no runtime code modifications. Xvfb, software rendering, four-core CPU quota and 4 GiB RAM limit. Exact AppImage and ISO SHA-256 match prior trial. Initial concurrent launch collided on /GS.mem, one emulator aborted; staggered relaunch succeeded. Both exact GT3 identities matched, independently staged and attached in session 3. Both reached native i.LINK settings on first native entry, generation zero. Console ID 2 confirmation did not initiate countdown; ID 1 confirmation did. Both chose Compete. Not an unambiguous strict P0 cold acceptance pass.

## Actual live racing and speed setting changes

Two distinct driver HUDs, Super Speedway, Altezza RS200 and SLK 230 Kompressor, automatic, Racing. Native PCSX2 Tab turbo control, sequential screenshot sampling.

| Requested A/B | Sampled OSD actual A/B | Outcome |
| --- | --- | --- |
| 100/100 | 45/46% | Active frame exchange |
| 200/200 | 45/45% | Active frame exchange |
| 200/200 during ordinary controller input | 39/42% | Both cars moving (6/16 mph) |
| 100/200 | 46/43% | Active frame exchange |
| 100/100 restored | Both settings restored | Active frame exchange |

Achieved speed never doubled; host/rendering/relay throughput bottleneck not isolated. These are sampled values, not means. Sequential lap-clock screenshots cannot prove exact synchronization. Bounded turbo setting changes are live qualified in this environment, not full-race or 200% achieved-rate qualification.

## Cancellation, positive result-object candidates and second race

Read-only result probe during active exchange returned valid race-object candidates on both peers, all first-goal/result-started/all-finished/board flags false, completed=false and membership_locked=true. Not completion proof. Native Start cancellation: 4,128 PFIS successful completions each, 8,256 total. Both returned to course selection in session 3, generation zero. Monitor changed from frame-history-unresolved to menu-return-unverified, completed=false (31 stable return samples); probe correctly refused outside fresh frame exchange. Same resident session reentered second native race with both driver HUDs and renewed frame exchange, no restart.

Final retained active checkpoint: 4,620 / 4,621 PFIS successful completions, total 9,241 across both race entries; 492 / 493 in the second. Zero failure/future/cancelled replies and RPC timeouts; both workers healthy, generation 0, gate waits=2, ready releases=2, timeouts=0. Normal quit removed all three owned PIDs; emulator logs reported graceful shutdown, zero OOM kills, exact exit codes not captured.

Evidence ZIP GT3-live-speed-settings-reentry-evidence.zip SHA-256 d965915a2a8870de83152a5a1d72036381232ce4496b5a327ca72e8f009ca386. Screenshots, raw launcher log, timestamps, input helper, verification and cleanup; no proprietary assets. Full normal race finish/results, actual accelerated throughput and post-finish topology changes remain unqualified. No P0 gate increment, no default enable and no runtime change.