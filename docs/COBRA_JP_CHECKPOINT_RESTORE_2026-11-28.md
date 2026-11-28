# JP reference checkpoint and cold restoration follow-up
2026-11-28 UTC. Research only; no playable release qualification.

## Existing fresh-boot evidence recovered in this session

The local v6/v7/v8 JP trials use independent original dongle and SRAM copies, stock PCSX2X6 0.2.22 Linux, stock scheduler, manually restored Lady role bit, synthetic completion flags, paused frame relay. The three evidence archives were actually present locally; each listed member SHA-256 was independently rechecked.

| Archive | Completed pairs | SHA-256 |
|---|---:|---|
| CTA-JP-Reference-Checkpoints-v001.zip | 168 | 923250b49725ab7ca20477f1b12532f60e8e3d3ea702329f74f585c387ffa7c4 |
| CTA-JP-Reference-Checkpoints-v002.zip | 746 | 06703323f91624f40227036d9ad169fa16afe1ef2f58da53554a0f5b567d5866 |
| CTA-JP-Reference-Checkpoints-v003.zip | 811 | d1508ffd0d64ad7e02205c78b73b0fa8369d59287228fb9e2c28bab88ff7b514 |

The v7 simultaneous and v8 staggered input sequences reached player-count screens but two-player option remained disabled. v8 final screenshots show respective Cobra/Lady labels, red Japanese text "2人プレイはできません", both player-count menus; countdown 13 vs17. All three traces remained state 0x200 and source length 54 in each direction, despite native receipt progression. In contrast the historical EX EXP-LINK-003 documented state 0x600 and variable lengths in actual co-op combat. These values describe observed progression, not sufficient eligibility predicates. The historical EX input ordering and exact checkpoints are not recovered. The timing of Lady role restoration (early in JP versus after 260 pairs in historical EX) is another uncontrolled difference; no causal claim.

## Fresh processes and paired restoration

Restored v003 checkpoint-350 PCB1/2 in newly launched stock emulator processes with StartPaused=true. Original revision, role and packet counters 1697/1696 checked before resuming. Both trials used the same two original state files with new disposable profiles. First v9 trial accepted two pairs then aborted on multiple packet cycles after ambiguous hotkey observations; no repeated publication, no continuation of failed session.

Second v10 trial advanced cabinets serially, requiring observed Running or one native counter increment, then stable Paused, before issuing another F10. It rejected more than one counter advance and missing observations. This controller is in the local evidence harness, not registered as a production engine. Serial observation cannot independently count every serialized guest frame or guarantee stock GUI timing. The successful run completed:

- 160/160 pairs, 320 native receipt checks; 160 expected and 160 preceding sequence relations, no other.
- All before-source SHA-256 recomputed from captured payload bytes.
- Native counters 1697/1696 ->1857/1856, one-count gap throughout.
- 160 mode3 pairs, state0x200, source length54 each direction.
- Additional coin input attempted at pair1..13 and simultaneous pedal at pair41..66. Both screens remained on credited title screen at end; game input delivery not independently verified on restored VMs. No inference that the attempted start necessarily failed at the game protocol layer.
- New paired checkpoints saved at 100 and 160 pairs, not independently cold restored.
- Both emulator processes exited normally. No production protocol registration, no automatic release, no new gameplay claim.

Output archive CTA-JP-Reference-Checkpoints-v004.zip, 61931877 bytes, SHA-256 2199c90ad4f81e7f4d3bc897548384cedf52e4f0512200f7e75e6d0658ef5f35; all member hashes verified after reopening. Trace SHA-256 9546cf19c29a2b5a9ae33e2192df57a1de56944e1b3b4012c5cd86490b7b7bc8, harness SHA-256 aa6c73516d126b04efae530e358d69c290429e92db86be2941b8bd3304db074f. Archive contains private local checkpoint files and is not committed to Git.

## Qualification and next discriminating test

Full local feature suite 178/178 passed. This local snapshot is not necessarily latest main plus feature. Original SRAM, JP and EX dongle and shared read-only CHD SHA-256 match original inventory. No original modifications.

First verify coin/pedal delivery on the restored title screen with a single-cabinet control and original emulator input mappings. Then reproduce historical EX co-op selection with the same host controller and compare actual game-layer peer status/selection transitions before porting. Do not infer gameplay readiness from header consumption, mode3, good32, or packet-counter alignment. The fresh JP trials already demonstrate that these indicators can all pass while co-op is disabled. Production real-time timing, actual cooperative JP play, full stage and cross-platform tests remain open.
