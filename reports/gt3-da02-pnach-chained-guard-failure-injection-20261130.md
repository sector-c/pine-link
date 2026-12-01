# DA02: VSync staging false-completion counterexample and chained-commit repair

**Date:** 2026-11-30. **Scope:** four isolated stock PCSX2 2.9.129 Linux / original GT3 USA 1.10 disposable VM trials, independent process launches, no Cabinet Manager, no PINE guest-memory writes during native installation. This is not production-qualified automatic attachment.

## Discovered failure in the previous guarded patch

The initial `research/gt3/pnach_vsync_stage.py` patch text generator (commit 603bf426) evaluated 43 original 32-bit predicates (87 halfword D-code conditions including a first-instruction sentinel) independently for five VSync chunks and placed the first adapter instruction last. A failed condition in a *middle* chunk could skip that chunk without preventing later chunks from executing, including the final code sentinel and 11 native heap metadata writes. A successful marker was therefore **not a proof of complete staging**.

The controlled live failure injection on stock PCSX2 deliberately made the *third* chunk's sentinel condition expect 1 when actual memory contained 0, leaving the other four chunks unchanged. The emulator applied all eligible chunks; exact readback showed **446 native code bytes missing**, the first-word sentinel incorrectly set to `0x3C0C00AF`, and **all 11 heap metadata edits applied**, even though the third code chunk had never executed. All 14 activation hooks remained original and the disposable VM stayed running. This is a concrete **unsafe false completion** and forbids automatic hook activation based only on the old sentinel.

For comparison, a control run with all five first conditions intentionally false skipped every chunk: zero code bytes changed, original heap and 14 hook sites preserved, original PFWE handler unchanged, VM remained running. The test made no PINE installation writes.

## Repair: monotone chained progress word

Commit `b683ddcccf8a8d97d13c7de79a21c80d1673f133` updates the research-only `render_vsync_stage` generator to reserve a staging-progress word at `guest_base+0x0FFC`, after the actual 2,736-byte linked code and before the mailbox at `guest_base+0x1000`. **External admission must verify this word initially zero.** Each of five guarded chunks now requires the progress word to equal the preceding chunk number. After all of its data writes, that chunk writes progress=1, 2, ..., 5 **last**. The first adapter instruction and final allocator metadata are in the last chunk. Later chunks cannot advance if a middle chunk fails. Original 43-word GT3 conditions are still checked by PCSX2 on its EE CPU thread at VSync; all writes remain EXTENDED EE patch commands with D-code skip counts bounded to 8 bits. This repairs the specific false-completion hazard, **not** any more general allocator or IOP quiescence guarantee.

The exact updated source and its six focused regression tests matched local Git blob hashes `dee23c6181d975db56e1d619084969d6cc3a4fd2` and `96de231c5af93a871d137923352dfe6670701c67`. Focused tests: **6/6 passed**, including synthetic VSync interpretation of a failed middle chunk and complete/repeated valid staging. No default managed relay or resident PFWE/ACK implementation changed. No new full offline regression was run because the post-integration regression requirement was already satisfied.

## Repair live failure-injection qualification

On another fresh stock GT3 disposable VM, the repaired **1,145-command**, five-chunk VSync patch was loaded using native F9. The *third chunk's progress condition* alone was corrupted to expect 0xFFFF instead of 2. After two seconds of emulated VSync, the progress word was **2/5**, the adapter's first instruction remained zero, **969 code bytes were missing**, **all 11 native allocator words stayed original**, and all 14 hook sites remained original. Removing the patch and reloading F9 left progress 2, sentinel zero, hooks unchanged, and PCSX2 running. No false-complete marker, no accidental hook activation, and no PINE installation writes. As expected, the incomplete scratch arena was not freed or reactivated.

## Repair full native live qualification

A separate fresh stock GT3 disposable VM applied the **uncorrupted** 1,145-command chained stage with PINE installation writes prohibited. Source preflight, base `0x00AFC440`, code length 2,736, all 695 original code/heap words and full native allocation metadata verified. The per-chunk progress word reached **5/5**, and its original code first instruction `0x3C0C00AF` appeared only after the final chain commit. Active VSync reread kept the entire code image stable. The stage patch was removed and F9 disabled, then the separate existing 14-hook native patch applied and was disabled; all hooks verified by readback.

Actual GT3 entered Arcade > i.LINK Battle via normal UI input, registered native handler **0x00AFC790**, handoff=ready=1, native thread ID 21, heartbeat **33 to 111**, and fresh generation **164117873**. One post-install normal research PFWE STATUS callback produced guest ACK **ID 1** with the matching generation, fault=0, idle event mailbox, and **exact original-game 76-byte native status block**. The original PINE client closed, a new independent client observed the same handler and generation at heartbeat **238**, while PCSX2 remained alive. The separately owned disposable VM, hub and Xvfb all exited **0/0/0**; no non-owned emulator was terminated.

## Decision and remaining boundaries

**Qualified narrowly:** chained patches avoid false completion after a failed middle stage, and the unmodified chained variant performs one working stock-emulator native PFWE installation with generation-bound acknowledgement and no PINE installation writes.

**Not qualified:** a guest-owned atomic heap allocation, IOP/DMA quiescence, process- and save-state-authenticated reset epoch, all-or-nothing multiword rollback after partial installation, safe hot-free, unattended non-owned writable attachment, reconciliation of already-published PFIM/PFIS/PFWE traffic, or two actual independently running consoles. An incomplete arena is quarantined, not automatically repaired or reused. Keep PR #38 **draft**. Preserve existing PFWE, ACK and replay rejection code untouched.

Evidence archive: `gt3_da02_pnach_chained_guard_evidence_20261130.zip`, SHA-256 `0ab6050864a340d01135354e81978a393a62bed701b529e49194882fef634cb3`. Contains the exact four test harnesses, live stdout, PCSX2 emulator logs, updated generator and tests; no ISO or BIOS. Selected hashes: old-partial log `a488a43119fc79235bc072eee011f26d79f9d4d2d63d3fe63cbadb1fa17d9533`; new chained-partial log `a7ec9f6e1b703fd32745a5b8288e187ccc9b5a021ee79fa39daa28b2dcd68e3a`; new fully successful native-chain log `939ab81d10d19f3d723a5c3318e54e4d20f27a3a0ba538300390345dcc9db05f`.
