# GT3 original ISO live coalescing verification

Date: 2026-11-28 UTC. Research checkpoint, not production qualification.

## Configuration and provenance

Stock PCSX2 2.9.129 Linux AppImage, two independent emulator processes and local PINE endpoints 28101/28102, Xvfb displays, original Gran Turismo 3 A-spec USA v1.10 ISO (3,878,649,856 bytes; SHA-256 0946bb943a766d0afe057fbff5aa96132b16a797f3e3edc985a3b6d2f3afee0e), local PS2 BIOS. No modified ISO, savestate injection, synthetic PFIS submissions or gameplay state writes. Both guests reported PBPX-95503 / 8AA991B0 / 1.10. Fourteen executable anchors passed for each paused guest before installing the fourteen research hooks.

The private live test harness was reconstructed from the research source, reserves a 32 KiB native heap arena in each guest while paused, compiles and read-verifies relocated adapter code, then attaches the resident host before resume. It uses MailboxHost with a reconstructed late-worker readiness gate, not a full qualification of FullResidentHost or the public CLI installer. Exact Git blob matches verified for PR #4 relay (67d3cc6fc1984a7256d0543f7fbc47a71775e430), mailbox (2e2b710446d8193be4a5f233afb511a02995fa44) and session-key policy (03720fb6f8449d1091c596a664d39d47f5570ed5). The private harness and transcribed assembly are not a bit-for-bit checkout of all research files.

## Live outcomes

Initial attempt reached course/class/car/transmission selection before its bounded runtime expired. No PFIS evidence in that attempt.

Two subsequent fresh sessions reached Super Speedway through normal game menu input, with node_count=2 and node_mask=3 on both guests. Both native workers were ready. Genuine 124-byte PFIS requests received 992-byte replies, with advancing native guest sequence counters.

| Last recorded checkpoint | Session 2 | Session 3 |
| --- | ---: | ---: |
| Elapsed host seconds | 222.48 | 230.54 |
| PFIM completions peer 0 / 1 | 674 / 1210 | 1218 / 1750 |
| PFIS completions peer 0 / 1 | 1673 / 1672 | 927 / 926 |
| PFIS failure / future / cancelled replies | 0 / 0 / 0 | 0 / 0 / 0 |
| PFWE MESSAGE callbacks peer 0 / 1 | 328 / 320 | 320 / 328 |
| Redundant key messages coalesced | 1229 | 2313 |
| Guest native sequence peer 0 / 1 | 1673 / 1672 | 927 / 926 |

Total: 5198 PFIS completions and 4852 PFIM completions across the two successful sessions. These are measured at retained checkpoints, not lifetime totals. Session 2 used different guest arena addresses (0x924dc0 and 0x929e40). Session 3 used 0xafc440 in both independent guests.

Live screenshots show the right console driving at 32 mph in session 2, and the left console driving at 23 mph with a running lap timer in session 3. The other console appears to render the Broadcast spectator view in each session. Thus the original ISO can reach linked on-track gameplay, and either console can drive in separate sessions. Two simultaneous independent drivers have NOT been demonstrated. Role selection remains an open blocker. No completed race or production stability claim.

Evidence artifacts retained in the test conversation: GT3-stock-linked-driving.png, GT3-stock-alternate-driver.png, GT3-stock-live-traffic.jsonl, GT3-stock-alternate-traffic.jsonl. These are not committed here; no proprietary game images, emulator binaries or BIOS files are included in this commit.

Both emulator processes were terminated at the end of testing; no runtime hot-free or clean detach was attempted. Cgroup OOM kill counter remained zero.

## Next gate

Resolve Compete/Compete role negotiation, demonstrate two independently controlled cars and complete a race, then qualify reset/exit/reentry, full installer ownership and teardown, and CI. Keep the protocol research-only until those gates pass.
