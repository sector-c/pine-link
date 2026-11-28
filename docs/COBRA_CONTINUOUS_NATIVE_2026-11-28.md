# Stock Cobra continuous relay: first live results (2026-11-28 UTC)

Research branch from the verified paused JP gameplay commit 6f3c52c6e919fa51166c322fc31a550c90d32718, not from the custom emulator prototype. No merge, no automatic writable protocol, no emulator or game executable patch.

## Test setup and measured results

Stock PCSX2X6 0.2.22 Linux, independent original JP cabinet profiles, original scheduler SHA-256 and eight instruction anchors, local PINE, private verified v17 pair1600 combat checkpoint (counter 5746/5746, state 0x600, flags 0x61/0x69). Xvfb provided display surfaces only; no keyboard or window-focus commands. Launch with StartPaused=false, not F10. For trials 3–6 the harness SIGSTOPs each emulator process only once after observing the restored checkpoint, then SIGCONTs both before exchange. No further pause/step or process throttling during delivery. This Linux-only startup test fixture is not a production solution. Original file hashes unchanged, all VMs exited 0.

Read-only no-delivery control: 9512/9343 samples in eight seconds per endpoint; native counters 5746 ->6140/6137. Both entered mode2 at counter5777, after 1.43/1.40 seconds respectively. Median batched observation latency approximately 0.09ms, p99 approximately 1.97ms. Peer ACK/expected remained 152/152. No packet delivery in this control.

| Trial | Publications PCB1/2 | Verified dispatch receipts PCB1/2 | End condition |
|---|---|---|---|
| 1 sequential unpaused load | 0/0 | 0/0 | twelve seconds, no delivery |
| 2 simultaneous launch | 0/0 | 0/0 | startup skew guard never admitted a packet; observed absolute skew 4–243 |
| 3 one-time startup alignment, single polling loop | 33/32 | 32/31 | 1.785s, PCB2 counter delta2 before receipt observed |
| 4 independent busy-polling workers | 1/1 | 1/1 | 12s, degraded mode2; maximum observed poll gaps 48/60ms |
| 5 cached source single loop | 4/4 | 4/4 | 1.474s, lost combat readiness |
| 6 one-time native clock-role mirror repair, relaxed skew bound and native rebase receipt | 8/8 | 7/7 | 0.657s, PCB1 delta2, state0x602 and receive cursor reset |

All trial3 accepted packets mode3/state0x600/good32; receiver payload lengths PCB1 110–129, PCB2 132–173. No replay after an uncertain pending packet. Two outstanding publications at trial3 stop excluded from verified count. Screenshot after stop still shows casino gameplay; no new independent score/input validation. The live trial is brief packet delivery during a restored real combat scene, not proof of sustained real-time multiplayer. Trial4 no error exception is not a successful gameplay result. CPU/polling contention and age checks are plausible contributors, not isolated causes.

## Native dispatch completion and role timing

The original receive header is cleared before the later command dispatcher reads the body. EX receive 0x1d1dd0 / JP 0x1d1f10, EX dispatch 0x1d1ff0 (JP relocated). The dispatcher advances its cursor at context+0x1c through the terminator, then clears context+8. The original TX builder appends four zero bytes, and native source excludes the last byte. All 3200 v17 source records end in three zeros. At all six saved v17 checkpoints (800/1200/1600 pairs, both sides), the RX cursor equals RX + previously delivered peer source length - 2, and TX cursor context+0x20 equals TX + native length field. This is a stronger observational predicate than header clear alone, not a guest-owned mutex or formal atomicity proof.

Trial3 used repeated counter-bracketed native source snapshots, preserved framing/checksum/tail padding, wrote the RX body before the first header word, left already-restored completion/role flags untouched, checked native ACK and sequence, cleared header, cursor and command, and required counter+1. Stock PINE batches remain sequential non-atomic memory operations; there is a check-to-write race. Trial3 stopped at ambiguous observation; no retry. Unqualified for production.

Original sender EX 0x25d4a8–0x25d4b4 / JP 0x25d628–0x25d634 derives a GP-relative clock-role mirror from the native transport role getter. ELF startup GP EX 0x5a1ef0 / JP 0x5a20f0, relative -0x7124 => EX 0x59adcc / JP 0x59afcc. Both saved JP combat cabinets had mirror zero, despite Lady flag0x08. Receive sets context state bit0x100 from this mirror (EX 0x1d1e00 / JP 0x1d1f40) and uses native follower-clock correction. Trial6 set only Lady mirror to 1 at startup after stock guard, in addition to the existing checkpoint flags. Observed Lady state0x700, seven complete native receipts, including one native counter change of -1 to5752, exactly received wire counter5751+1. Cobra remained0x600. Host never wrote native packet counters, gameplay mode or score. Changed skew and receipt conditions together with role mirror; not a controlled proof that role initialization alone fixes real-time gameplay. Trial6 stopped on a missing receipt and did not outperform trial3.

## Source and verification

Added pure research helper research/cobra_continuous_contract.py for header-last publication and native dispatch validation, including explicit follower rebase allowance. It does not call PINE or initialize roles and cannot establish exclusive RX ownership. Seven new tests; local 197/197 tests excluding separate native-emulator patch tests (207/207 in the larger local snapshot). Exact helper/test blobs 5b7e82706e58ba9e06c0c287dc88ffb43383f185 and a0631cf154e37a60a656cfdcd924ab0d42d4b3be. New helper not yet exercised as the exact integrated live loop. Latest main has not been reconciled.

Private archive Cobra-Continuous-Native-Evidence-v001.zip (2296683 bytes, SHA256 dceb48b8fc2c83a7b03c8f14c3a4929af6c832b8ded95200764fbf6f13ec1afb); 34 payload files independently hash-verified after reopening. Contains private harnesses, scalar timing traces, candidate receipts, screenshots and test logs; no original binaries or save states. Keep the private archive with the earlier JP combat checkpoint.

Next: retain stock original scheduler, separate role mirror initialization from receiver timing; capture receipt before expensive TX sampling, qualify safe buffer reuse across missed observations using native parser completion semantics without pretending old ACKs are new receipts. Establish sustained cooperative combat with independently verified input and scene transitions on stock JP and EX before automatic protocol registration. No requirement for custom PCSX2X6 or X11 frame driver in the proposed production path.
