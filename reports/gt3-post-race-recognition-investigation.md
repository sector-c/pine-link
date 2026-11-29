# Post-race recognition investigation — 2026-11-29 UTC

Scope: follow-up to the completed driver/spectator race report at 8e421508. Original USA 1.10 CORE.GT3 SHA-256 fdcea2aa43231873592adee0fb96499f2e40979e0269191af1eafcf95da12b0b. Stock PCSX2 2.9.129, fresh disposable profiles, real --gt3-hub with opt-in first PFIM correction and --observe-results. No native race state writes, no production release change.

## Timer investigation
Original executable confirms embedded ResultLinkBattle field offsets. Both countdowns initialize to 20 seconds; native wait and end update paths can decrement below zero. Result board clock increases without an upper clamp; separate animation threshold is nonnegative. Old generic +/-120 s bound was arbitrary. New per-field domains reject nonfinite values, countdowns above initial 20, and negative board clocks/thresholds; field name, raw word, decoded value are reported. The former nine generic timer rejections occurred both before first goal and at results; exact historical peer/word unknown. The timer limit is a confirmed validation defect but not a confirmed cause of those nine samples.

## Live diagnostic and cancellation boundary (first patch 6be64d97)
Both native consoles reached settings on initial entry. Two native gate releases and zero gate timeouts. Negotiated left spectator and right driver. Both displayed valid race views yet both were rejected by the old view==0 guard with view 1. Manual per-peer diagnostics and bounded monitor rejection reporting worked. Native Start cancellation (not normal finish) returned left to waiting and right to course selection, same generation zero. 6046/6046 PFIS completions; zero failure/future/cancelled replies or RPC timeouts. Both paused through emulator controls, then post-frame-audit returned:

- host_idle=False; guest_drained=True
- native_sequences=(6047,6047); native_topologies=((2,3),(2,3))
- lane_states=((0,0,0),(0,0,0))
- reasons: host work or callbacks remain; native topology still present; native-used adapter reattachment unqualified
- membership_locked=True

A drained guest mailbox and native menu return do not constitute a clean host/native migration boundary. No resize attempted. Normal quit removed both emulator processes and launcher. No strict issue #15 pass counted.

## Second correction 80f78c54
Static examination identifies view as a selector copied independently from the local role flag. Native code at 0x185454 and 0x185488 calls the same registration routine with an embedded result pointer or null respectively. The routine stores the nonnull pointer at race+0xc884 and calls its start method (0x181558, 0x181570). The observer now requires the registered embedded result pointer, separately observes view and local role flag, and no longer treats view=1 as spectator. It still requires validated identities/anchors, consistent samples and timer domains; no candidate can mark completion or authorize membership. An unregistered result object may explain invalid timers but was not demonstrated in the previous trace. Role flag mapping, registration lifetime and timer domains need live correlation on both role types. The second correction is offline verified, not yet live-run.

## Verification
Full local regression 714 passed, 9 skipped, 195 subtests; original core 44/44 anchors. Both changed blobs of second correction match local tested files (as did all eight first-correction blobs). Evidence ZIP GT3-post-race-recognition-investigation.zip SHA-256 5de6bf7651ae5ccac9079794d894c53f69ba36c5145889f6d6087095a49d1220, native screenshots, raw live log, anchor check and regression output. No proprietary executable, BIOS or ISO.

Next: live registered-result/role correlation throughout a full finish; establish native END event and fresh race identity; distinguish cancellation and completion on all participating roles; collect paused native boundary after finish and prove host/callback drain, native reset/reattachment with a new generation, and old-generation rejection before changing membership policy. Keep frame-history latch, opt-in correction, and issue #15 open.
