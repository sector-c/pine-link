# GT3 stock ISO Compete/Compete: live two-driver proof

2026-11-28 UTC. Stock PCSX2 2.9.129 Linux, original GT3 USA v1.10 (PBPX-95503 / 8AA991B0 / 1.10), two disposable VM profiles, local PINE sockets 28101/28102, 4 GiB runtime memory limit. Same research relay, selector-zero coalescer and mailbox host as PR #4; the private reconstructed adapter/installer harness is still not a qualified production installer.

## Root cause and correction

A new trace of the mixed-role attempt showed native state announcements `1001000000000000` from peer 0 and `1002000000000000` from peer 1. The first is Compete, the second Broadcast. This was a menu selection issue, not evidence of a PFIS transport defect.

The [reference connect page](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/game/menu/arcade/T013_arcade_ilink.cpp) updates the local live/play choice from the currently focused button while the shared countdown runs. [The reference driver header](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/include/engine/pdi/T541_pdi1394.h) defines PLAY=1 and LIVE=2. The reference is the earlier revision; the candidate addresses and role interpretation were corroborated by the 1.10 live values and messages, not assumed from source matching alone.

Procedure: enter Arcade > i.LINK Battle on BOTH consoles. On each, use the original controller left direction to select Compete **before** confirming either one. Both consoles initially showed live/menu flag 1; after left input both showed 0, with the shared countdown still 540. Confirm once on the first console. The other console can complete its countdown without additional confirmation. Both guests announced `1001000000000000` (native host request IDs 1422 and 2446 in the encoded relay ID space). No Broadcast announcement occurred in this successful trace. Both guests independently reported node count 2, mask 3, driver counts [2,2,0,2] and sorted role states [1,1,15,15,15,15,15,15].

Do not manufacture a PLAY packet or write the menu role. This test used only original controller input for menu selections. No relay semantics change was required.

## Driving evidence

Both peers independently chose Super Speedway, class C, automatic transmission and racing tyres/setting. Peer 0 selected a white Altezza RS200; peer 1 selected a blue MR-S S Edition. Both loaded distinct driver HUDs and the starting grid. During the race both drove at 42/40 mph (second/first) with synchronized lap timers 10.150/10.166 seconds. Asymmetric input then produced 36/0 mph (first/second), with the other car visible ahead on the stopped driver's view and timers 21.883/21.866. This is genuine two-driver gameplay, not a spectator view or a synthetic replay.

| Last retained checkpoint (282.79 host seconds) | Peer 0 | Peer 1 |
| --- | ---: | ---: |
| PFIM completions published | 1036 | 1544 |
| PFIS completions published | 2523 | 2523 |
| PFIS model frames submitted | 2523 | 2523 |
| PFIS failure / future / cancelled replies | 0 / 0 / 0 | 0 / 0 / 0 |
| Guest native sequence | 2524 | 2523 |
| Worker ready | 1 | 1 |
| Guest node count / mask | 2 / 3 | 2 / 3 |

Total 5,046 genuine PFIS completions; 2,580 PFIM completions; 1,921 redundant observed-key announcements coalesced. A request remained in flight at the retained checkpoint; these are not lifetime totals. Both VM processes were terminated after the proof; the polling harness reported an IPC rejection during disposal, not a clean guest shutdown. No hot-free was attempted. OOM-kill count remained zero. Race completion was not tested.

The retained conversation evidence comprises screenshots GT3-compete-compete-cars.png, GT3-compete-compete-grid.png, GT3-compete-compete-live-race.png, GT3-compete-compete-independent-input.png and GT3-compete-compete-traffic.jsonl (2,865 JSON records; SHA-256 23323cf29f2446410befe69d98514a35cdf05232c7ed24d379e39de5018a022f). No proprietary media or binaries are committed.

## Remaining release gates

Finish a complete two-driver race and verify results, disconnect/reset/reentry, production installer and lifetime ownership, safe teardown policy, full CI and Windows qualification. Do not enable GT3 by default on the strength of this research run.
