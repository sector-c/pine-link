# Return to the original Cobra gameplay reference
2026-11-28 UTC. Research only, no production registration.

## Positive control and evidence boundary
CTA Research's EX-COOPERATIVE-GAMEPLAY.md and manifests/networking/ex-cooperative-gameplay.json (EXP-LINK-003) document 3901 accepted guarded exchanges, 7802 native RX header consumptions, cooperative selection/tutorial/Story1 Area1 combat, Cobra-only scoring 500/0, initial native packet counters 1347/1345 and final serialized frames 6517/6515. Full area clear, remote damage and actual real-time synchronization not proven. The private checkpoint archives CTA-Link-Checkpoints-v001.zip and v002.zip are described in the manifest but not present as accessible files in this session. This report is not a replay of those checkpoints.

## Fresh original-scheduler control trials
Stock Linux PCSX2X6 0.2.22, separate prepared SRAM, original dongle copies, no mailbox scheduler replacement. The paused research relay uses synthetic native completion bits and restores Lady's role flag on the disposable VM; not original physical transport initialization.

| Revision | Accepted exchanges | Native receipt checks | Mode 2 pairs | Mode 3 pairs | Initial native packet counters |
|---|---:|---:|---:|---:|---|
| EX | 61 | 122 | 31 | 30 | 39/7 |
| JP | 84 | 168 | 31 | 53 | 6/61 |

EX control stopped on VM not paused. JP control used the explicit JP reference profile and required stable pause observations; stopped when one of two requested frame advances was not verified (counters before 90/145, after 90/146). All completed JP receipts independently checked against recorded peer ACK and sequence relation (84 expected and 84 previous). Counter difference remained 55. No input or cooperative gameplay trial in either run. EX trace predates explicit receipt-field logging; checks were part of relay acceptance, not independently reconstructible from logged payload hashes. Neither run matches the historical initial two-counter gap. Packet-counter differences are not necessarily serialized emulator frame differences.

Trace SHA256:
- EX 9db56ae6463c66a90f0155b0f55d899ee68d532bf0c414095212b7f5c83868c6
- JP 8b311b1c24f2177f6e38da4f37b35b429489f3d39d34fd2f82819a1f76ea338c

## Code and tests
The original-scheduler FrameRelay now accepts an explicit built-in JP research profile with independently matched addresses and J1 framing. It checks the full 288-byte stock scheduler fingerprint, normalized distinct endpoints, paused state and native receipt bookkeeping. No automatic JP relay registration. Six new reference tests and updated discovery fixture; local full suite 178/178. Source blobs matched local tested files: relay a3dbde13da3813d9ab5a2e116011b6d43abec2d2, reference tests 115d8d38644da0e6dfba8592238da7fece66c8e1, discovery fixture 7cc7adb006c871d9a5389bc26dc3be0e4b27b506. Branch changed concurrently; review latest diff and rerun on merged base before release.

## Next gate
Obtain private verified paired checkpoints if available. Reproduce actual EX gameplay and independent input, then JP. Independently verify frame-advance completion, align starting counters and record actual emulator frame skew separately. Distinguish no packet cycle during load from missed hotkey. Do not blindly replay an ambiguous advance or publication. Only after both positive controls pass, preserve native receipt and progression invariants in the continuous implementation. Mailbox remains isolated research, not the baseline. No release or main merge. Test processes stopped; original CHD, SRAM and dongle SHA256 values match original inventory.

## Aligned late-counter JP reference (follow-up)

Stock PCSX2X6 0.2.22, two fresh independent original JP dongles and prepared SRAM, verified stock scheduler on every exchange. Both were independently paused at native counter 1347 (threshold 1345); ACJV::START and GunCon2 initialization log markers present, FMV started marker not observed. Lady role flags 1 -> 9 on paused disposable copy after original instruction verification, synthetic completion flags only thereafter. No mailbox adapter, no save state, no service-menu entry, no game-state or input writes. The reference host requires stable pause and rejects unexpected advancement; no automatic writable protocol registration.

100/100 exchanges completed, 200 native header consumptions and receipt checks, 100 matching sequence and 100 preceding sequence, zero other. Both packet counters 1347 -> 1447, zero packet-counter skew throughout. 31 pairs mode 2, 69 pairs mode 3, native state 0x200, good count 32, source payload length 54 each, final flags 0x61/0x69. Both captured screens show the same Sofdec/ADX startup logo (not cooperative gameplay or evidence of actual guest-frame lockstep). Both emulators exited normally. No new input test, no service LINK ON 2 test, no release qualification. Full local feature suite 178/178 after the run. Local relay and reference test blobs match GitHub as listed above. Original SRAM, JP and EX dongles, and read-only CHD rehashed unchanged. Exact trace SHA256 f3244d43001fd0f77ac9af7a74d95890d717ad742079ac0d34b3e38bae53ceab; harness SHA256 376fed2389c85d39611ba89e4387356cc60d5b49caa5e154a75b032cc6dacdb8. Private evidence ZIP includes trace, harness, test log and screenshots.

The missing private CTA-Link-Checkpoints-v002.zip (slot9 paired combat, previously cold-restored successfully in EXP-LINK-004) is the highest-value input for a repeatable EX gameplay positive control. v001 and v003 supplement earlier and later checkpoints. Until available, cold boot reproduction is possible but slower and not equivalent to restoring that verified state. Do not confuse packet counter alignment with serialized emulator frame alignment.
