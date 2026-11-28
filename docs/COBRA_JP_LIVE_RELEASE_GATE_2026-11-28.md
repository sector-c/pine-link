# Cobra JP guarded live release gate (2026-11-28 UTC)

**Decision: NO-GO for playable release candidate.** Research remains reviewable.

## Experiment
Two cold-boot JP PCSX2X6 0.2.22 Linux instances with independent prepared SRAM and disposable locally modified dongles; local Unix PINE. Exact committed research mailbox host blob 4f7d6db59347a1e417b6d44c01ebcd618b2b4e0d; explicit Pair.begin/step and one-second external guard, not Pair.run. No frame stepping, save states, or game-state writes outside the experimental mailbox. Both reached fresh preflight, complementary role flags 1/9 or 0x61/0x69, and mode 3. All 105 approximately one-second progress observations report both mode 3 and good count 32. Last recorded direction counts 5652 and 5558 (11210 total); no final acknowledgement snapshot, no claim of all-packet delivery.

## Gameplay acceptance
JP title screen with credits observed. Credits entered separately; PCB1 Return followed by B/Q/Return trial inputs; no explicit pedal/start input sent to PCB2 in this run. Lady player-count screen showed two-player disabled, then mode and single-player character selection. PCB1 displayed black transition screen across repeated captures while both emulators continued running and exchanging staging packets. The intended staggered-start procedure was attempted but exact native input/transition timing was not isolated; not a proof that all staggered sequences fail. No cooperative combat. Software-rendered speed varied and was below 100% on both captures (72% and 68% before disconnect). No service-menu LINK ON 2 test. Mode 3 and good count cannot substitute for observing shared gameplay.

## Fault injection
Deliberately sent SIGTERM to PCB2 after the last periodic progress sample; external Pair.guard rejected unexpected revision or VM state. Harness exited and stopped both emulators and X servers within the next observed three-second interval. This demonstrates bounded shutdown in this harness, not a production reconnect or guest cleanup guarantee. Pair.run itself was not exercised live; no hot restart, reconnection, or stale-packet acceptance test. No live restoration attempted.

## Regression and preservation
Local full feature unittest suite: 172/172 OK after experiment. Original CHD, SRAM, JP and EX dongle SHA-256 values unchanged against original inventory. Original game files not distributed. All experiment processes stopped. Evidence log and screenshots retained separately. No production registration, protocol enabling, or merge.

## Next acceptance gate
Investigate game-layer start/join state, peer state propagation, scheduler timing and ownership, and compare with previously verified paused EX cooperative trace. Verify actual per-frame gameplay state and independent input on JP, not merely link counters. Isolate input mapping and timing with a single-cabinet control, then perform controlled JP two-cabinet join attempts. Repeat on EX; qualify reset/disconnect/recovery, Windows, and latest main reconciliation before considering release.
