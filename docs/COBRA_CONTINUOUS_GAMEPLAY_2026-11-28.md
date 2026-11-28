# Continuous native JP relay: bounded gameplay and input milestone (2026-11-28 UTC)

## Status

Stock PCSX2X6 0.2.22, original JP scheduler and original game code, local PINE only for live relay, no per-frame pause, X11 frame driver or emulator patch. The candidate sustained 20, 30 and 45-second wall-clock sessions and a normal-boot-before-restore input trial yielded Cobra 800 / Lady 500 points with changing original outgoing player-control fields. Both retained nine lives. This is bounded, reduced-emulation-speed cooperative gameplay evidence, not full-speed playability, an original cold-start solution, full stage completion or production qualification. EX continuous operation has not been tested in this series.

## Changes and evidence

Observe native dispatch before sampling TX, retain header-last publication and stable snapshots. After a pending observation expires, resume only on a repeated observation of the empty native receive cycle (state base|2, cursor equals the RX address, command zero, header clear, counter advanced). Do not count expiry as receipt or repeat the immediately previous unconfirmed source. The original sender transmits its current TX image without requiring a new image every scheduler call. Candidate allows at most two consecutive repeat publications of the same source counter/hash after matching dispatch confirmation, at a different recipient cycle, while source metadata is still current and sequence is expected or previous. Native follower mirror 1 for Lady; no host counter writes. Tested skew limits 3, 12, 30, chosen empirically, not protocol constants. Trial14 observed max publication skew 4, so the larger bound is not isolated as the causal improvement.

| Trial | Seconds | Publications | Matching dispatches | Clock-verified | Ambiguous clocks | Expired | Pending at end | Outcome |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| 10 | 5.203 | 225 | 224 | 222 | 2 | 0 | 1 | Pending header timeout |
| 12 | 11.306 | 454 | 454 | 454 | 0 | 0 | 0 | Mode2 fallback |
| 13 | 7.193 | 197 | 195 | 195 | 0 | 2 | 0 | Mode2 fallback |
| 14 | 20.000 | 954 | 952 | 952 | 0 | 0 | 2 | Bounded completion |
| 15 | 45.001 | 1665 | 1658 | 1654 | 4 | 5 | 2 | Bounded completion; input harness failed authentication |
| 16 | 30.000 | 623 | 619 | 618 | 1 | 2 | 2 | Bounded completion; no observed game control changes |
| 17 | 30.018 | 659 | 654 | 652 | 2 | 3 | 2 | Bounded completion; both players respond and score |

Trial7 nominal half-speed failed after four matching receipts. Trial7/8 contained a diagnostic cursor comparison to literal zero rather than the native RX address, corrected before trial10. Trial9 aborted before delivery from simultaneous startup GS.mem collision; later launches staggered. Trial11 longer pending timeout failed after three receipts, mode2. Trial10 trace lacks raw payloads; receipt/clock classification is from trace fields and candidate checks, not independent byte audit. Trial12–17 exact raw trace re-audited; matching but ambiguous counter advances are excluded from clock-verified totals. Native follower rebase counts: 27, 16, 75, 165, 78, 71 respectively. Confirmed-repeat publications: 174, 78, 414, 703, 236, 277. Each completed run retained mode3 in stable observations. A missed observation can be accepted by the candidate as a dispatch-only confirmation with ambiguous clock; audit explicitly excludes it from verified count. No guarantee of global non-replay after intervening images or native counter wrap; repeat gameplay side effects not fully qualified. Expiry records lack raw header/cursor observation, so audit verifies classification consistency, not ownership proof.

## Input milestone

Trial17: both stock VMs boot normally to mode2 and counter >=800; pause once for load of known paired JP checkpoint1200 (counter5346, score0/0, nine lives). Both ACJV::START markers present; explicit GunCon2 Set Param and FMV started markers not observed. Lady mirror changed from 0 to 1 once while paused; existing synthetic transport completion flags inherited. Resume both, run continuous relay for 30 seconds; X11 used only for setup, ordinary test input and screenshots, no frame step or pause during delivery. Earlier trials used one-time Linux process suspension at alignment. These are fixtures, not production dependencies.

Player1 test pedal/aim/trigger at 1–5s; player2 at 6–10s. Source opcode 0x0c prefix field observation at byte13, only publications with this prefix: 330 Cobra samples, five distinct tuples, versus 307 Lady samples, four distinct tuples. Prior trial16 early restore had 267 Cobra samples / 342 Lady samples and one distinct tuple each. Trial17 Cobra nonzero changes observed 1.31–5.13s; Lady 6.51–10.27s. Screenshots show Cobra hit during first interval, final scores 800/500, lives9/9, timers33.91/33.55. The 0.36-second timer separation, final actual speed readouts 13%/14%, and earlier input screenshots up to 24% show the environment is far from full speed. No independent remote damage/actor-memory equivalence assertion. Normal-boot-before-restore is the observed input-enabling difference, not a fully isolated root cause.

## Artifacts and tests

research/cobra_continuous_jp_candidate.py is exact tested candidate14 except removal of local sys.path injection (blob 32fedeec4b54c32b22707ee9a5db4791059caead). It is not registered or a supported command-line driver. tools/verify_cobra_continuous_trace.py (blob 39aae993d92c71bdca34c7b01b72cfb40695edb1) independently checks source hash, framing, native dispatch, repeat bounds and clock classification. Seven new audit tests; 204/204 applicable local regression tests pass, excluding ten separate custom-emulator prototype tests. Latest main not reconciled or tested.

Private Cobra-Continuous-Native-Evidence-v002.zip: 9549979 bytes, SHA256 33a492fcd97faf79c168210e857d680eb8b409cfba3d435185603be4f34e9a77, 72 payloads hash-verified after reopen. Includes exact live candidate SHA256 a49961650fd53167beaa41a3c5af9778da1af37ccddd9e2e4769532307c7836d, launch fixtures, traces, screenshots, input logs, auditor/tests. No original binaries or savestates; depends on private earlier combat checkpoint. Do not publish raw game-runtime traces. Both final VMs exited0, original SRAM, JP/EX dongle and CHD hashes verified unchanged. No main merge.

## Next qualification

Full-speed stock emulator pair (hardware accelerated or adequate CPU), repeated live input/control tests, full stage and transitions, EX parity, clean boot and role setup, then simplify and test production error/recovery handling. Non-atomic PINE buffer ownership and observational timing races remain unresolved; no production registration or release claim.
