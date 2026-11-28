# JP original-scheduler player-entry reference trials
2026-11-28 UTC. Research only; NO-GO for playable release. Stock PCSX2X6 0.2.22 Linux, original verified JP dongles, independently prepared SRAM, read-only shared CHD, explicit paused FrameRelay, manually restored native Lady bit, synthetic completion flags. No instruction patches, mailbox adapter, or selection/score writes.

## Live results
| Trial | Completed paired exchanges | Native receipt checks | Initial packet counters | Final accepted packet counters |
|---|---:|---:|---|---|
| v6 startup | 168 | 336 | 1346/1345 | 1514/1513 |
| v7 simultaneous entry | 746 | 1492 | 1345/1346 | 2091/2092 |
| v8 staggered entry | 811 | 1622 | 1347/1346 | 2158/2157 |

Total 1725 accepted pairs, 3450 in-engine native receipt checks. All completed pairs maintain one packet-cycle skew. v6 terminated on ambiguous step: after [1514,1513], observed [1514,1514]; PCB1 did not show a running state or packet advance. Do not count partial attempt. v7/v8 changed the external research harness to return after stable pause and a bounded 200ms observation window when no packet advance is visible, allowing the existing bounded driver to request an additional step only on the still-pending VM; never republish pending payload. This does not prove GUI hotkey completion or exact guest frame lockstep. v7 and v8 ended by operator SIGTERM, both VMs exited 0. No transport library code changed. v6 initial attempt also hit Xauthority error and was restarted.

## Verified controls and gameplay
Actual stock emulator source maps GunCon2 A (configured Q) to Cobra's JVS_BTN_3 pedal and USB trigger to JVS_BTN_LEFT; C configured as JVS coin. Generic JVS Button1 and Return are not the verified pedal. Both v7 cabinets display the linked attract banner and respective roles, receive one credit each, then enter native player-count screens following Q on both at accepted exchange 383 (release 406). Both show Japanese two-player unavailable. Additional credits did not enable it. v8 credits held exchanges 210–220, PCB1 pedal 350–370, PCB2 remains credited at title. PCB1 still shows co-op unavailable. An attempted PCB2 press at exchange 500 was overwritten by release while saving; not counted. Actual PCB2 pedal held 604–639; both reach player-count screens, co-op still unavailable. No successful cooperative selection, combat, or service-menu LINK ON 2. Neither test isolates early role-bit setting vs historical EX role-bit restoration after 260 exchanges. No proof of exact reason for game-layer eligibility rejection. Do not infer all join sequences fail.
The old EX positive-control checkpoints are inaccessible, not owner-supplied. Prior report EXP-LINK-003/004 remains historical evidence only. Next isolate the original join-eligibility state and its peer update handler against the saved JP title and selection states, compare with original EX, and reproduce historical timing before revisiting continuous transport.

## Retained private artifacts
These archives were actually created in the current conversation, with member integrity/hash verification; not committed to Git. Cold restore not yet tested. No original CHD, dongle or BIOS files included. Save states contain user-provided game runtime memory.
- CTA-JP-Reference-Checkpoints-v001.zip, 25898638 bytes, SHA256 923250b49725ab7ca20477f1b12532f60e8e3d3ea702329f74f585c387ffa7c4. v6 paired exchange100, serialized frames2683/2682, counters1446/1445.
- CTA-JP-Reference-Checkpoints-v002.zip, 58589759 bytes, SHA256 06703323f91624f40227036d9ad169fa16afe1ef2f58da53554a0f5b567d5866. v7 paired exchanges100/500, serialized frames2682/2683 and3083/3084.
- CTA-JP-Reference-Checkpoints-v003.zip, 88223680 bytes, SHA256 d1508ffd0d64ad7e02205c78b73b0fa8369d59287228fb9e2c28bab88ff7b514. v8 paired exchanges100/350/500, serialized frames2684/2683,2935/2934,3085/3084. Internal manifest contains exact EE and archive hashes. All six inner save archives passed 7zz integrity check. Checkpoint350 was saved with Cobra pedal requested, not a clean pre-input checkpoint.
178/178 full local feature tests passed before live trials; main has advanced separately and is not reconciled. Original SRAM, both dongles and CHD hashes match inventory. All VMs stopped. No new production protocol, no release or main merge.
