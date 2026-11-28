# Stock GT3 repeat race and i.LINK menu reentry

2026-11-28 UTC, stock PCSX2 2.9.129 Linux, original USA v1.10 ISO, two independent disposable local emulator processes, PINE endpoints 28101/28102. The private reconstructed live harness was used, not the new managed_install.py wrapper. Both instances passed all 14 original executable anchors and installed/read-verified 14 research hooks at a 32 KiB allocation (0x00fcf840 in each independent VM). No game role, car, race-state or result memory was modified.

## Newly reproduced stale-key failure and fix

With the original indefinite per-generation key policy, an initial menu reset followed by settings entry left both games at native countdown 540 and no PFIS traffic. At the final retained checkpoint, 6003 PFIM completions and 5997 coalesced controls were recorded. Both native workers were alive. This is consistent with the original game's queue initialization clearing an announcement already forwarded by the host; causality is supported by the subsequent refresh experiment, not claimed as proof for all menu paths.

Reference: [T541 driver init/ackKey](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/engine/pdi/T541_pdi1394.cpp) and [original queue init](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/engine/pdi/pdi1394_rpc.c) show queue clearing and repeated key requests. This is the earlier decompilation revision; the new behavior was observed live on 1.10.

The opt-in finite refresh forwards a fresh actual selector-zero observed key request at most once per second per sender/generation when identical; all PFIM completions remain intact. It does not synthesize timer packets and does not change non-key or nonzero-selector forwarding. The old indefinite policy remains the default for existing callers; the live trial opted into 1.0 s explicitly.

## Live trial with refresh

- Both consoles reached settings after the same initial topology-reset pattern.
- An initial role attempt announced Broadcast from both peers, and the original game promoted one driver; cancelled from course selection using native input, then both returned to settings (generation 3).
- Both subsequently announced PLAY and independently reported role counts [2,2,0,2], role slots [1,1,15,15,15,15,15,15]. Both selected Super Speedway, class C, Altezza RS200, automatic, racing.
- First race started, with genuine independent driving. The keyboard-driven cars became stuck against barriers; no finish line or results page was reached. Native Start input ended the race and both returned to course selection. At 527.43 host seconds both guest PFIS slots were idle and each had 5843 published completions with zero failure/future/cancelled replies.
- Both selected another race through the original menus, without restarting emulators, changing hooks, replacing host, or releasing arenas. The native sequence restarted and PFIS advanced. The second race reached the starting grid and active driving.
- Native Start again ended the race. Native cancel returned both to i.LINK settings (generation 4), then Arcade Mode (generation 6). Both entered i.LINK settings again, and cancelled back out (generation 8). The same native workers remained ready with advancing heartbeats.
- At the final retained pre-disposal checkpoint the following cumulative metrics were recorded:

| Metric | Peer 0 | Peer 1 |
|---|---:|---:|
| PFIM completions | 6479 | 6508 |
| PFIS completions | 7008 | 7008 |
| PFIS submitted model frames | 7008 | 7008 |
| PFIS failure/future/cancelled replies | 0/0/0 | 0/0/0 |
| PFWE MESSAGE callbacks | 815 | 813 |
| Worker ready | 1 | 1 |
| Worker heartbeat (719.94s) | 130489 | 126441 |

Total 14,016 genuine PFIS completions, 12,987 PFIM completions, 11,342 redundant key announcements suppressed. The guest sequence reset between races (5844 to 1 then advancing to 1166). Retained log covers 719.94 host seconds, topology generation 8. The host remained resident throughout native menu exit and reentry.

Both emulator processes were then terminated and verified absent. IPC rejection during disposal was observed by the private polling harness; no hot-free or clean shutdown through the new managed wrapper was tested. No cgroup OOM kills. This is a live proof of repeat race entry and ordinary menu exit/reentry while retaining the executable allocations, not proof of safe runtime unload or arbitrary disconnect recovery.

## Source and evidence

Local targeted regression suite: 34 tests passed. Local Git blob hashes for relay 67d3cc6fc1984a7256d0543f7fbc47a71775e430, mailbox 2e2b710446d8193be4a5f233afb511a02995fa44, refresh policy ed0617e8836347b65ab490b1668b5d73441b1e6a, and updated key tests e3578d79c1a646bb8bf198eddc84e7eb67b49508 match committed files. This is not a full checkout or a full CI run.

Evidence retained in conversation: GT3-live-race-exit-course.png, GT3-same-process-race-reentry.png, GT3-live-return-to-arcade.png, GT3-live-ilink-reentry.png, GT3-live-reentry-traffic.jsonl (SHA-256 509904e918fe438db4f9fb991c4e9824a6fc00542453eb8c11fb4a27026b146e). No original game or BIOS files are committed.

## Remaining production work

The new managed installer composes existing paused heap reservation, actual source build, audited full-hook plan, resident host and process supervisor. Its orchestration tests are committed but not run locally because a full branch checkout was unavailable. It requires caller-owned, continuously paused disposable processes; it is not an automatic production launcher. Complete a competitive race and compare results, qualify the actual managed installer on stock PCSX2 and its disposal path, resolve safe lifecycle ownership (or explicitly qualify process-lifetime residency), verify full CI and Windows behavior. Keep production registry disabled.
