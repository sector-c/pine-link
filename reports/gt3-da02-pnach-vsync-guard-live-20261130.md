# DA02: stock PCSX2 one-shot VSync preconditioned native staging

**Date:** 2026-11-30. One native GT3 USA v1.10 scratch VM at a time, stock unmodified Linux PCSX2 2.9.129, independent launch, no Cabinet Manager. **Owned disposable experimental scope only.**

## Motivation and previous counterexample

The successful two-phase F9 install and same-process F8 reset/restage experiment establishes that the native 2,736-byte experimental PFWE STATUS-ACK adapter can run through stock patch reloads. A separate later run demonstrated the danger: 695 code/heap words and 14 hooks all read back correctly, but the emulator logged ~50 EE TLB misses and the game never reached native i.LINK Battle. Successful readback is therefore not a sufficient admission or runtime proof.

In exact PCSX2 2.9.129 source, Hotkeys.cpp triggers F9 via Host::RunOnCPUThread; VMManager.cpp calls Patch::ApplyVsyncPatches from Internal::VSyncOnCPUThread; Patch.cpp implements D-code conditional skip counters affecting **EXTENDED** write commands, not plain WORD commands. Ordinary type-1 game patch lines repeat each VSync until disabled. The research candidate uses these specific mechanisms to narrow the stale external preflight and repeated allocator-write risks.

## Live experiment 1: conditional one-shot marker

A fresh GT3 disposable VM at a previously qualified pre-link state selected guest arena 0x00AFC440. The harness prepared the unchanged opt-in 2,736-byte adapter, 11 original native-heap edits and 14 original hooks. It kept Pine.write_words prohibited during installation.

The first stage used **three** conditional D-code skip groups, 695 EXTENDED EE writes and a sentinel at the first adapter word. The first instruction, 0x3C0C00AF, was written **last**; all groups required its initial low 16 bits to be zero. Subsequent VSyncs should skip the group once the sentinel is nonzero. The emulator loaded the 698-line patch batch, exact code/heap readback passed, a further 1.5s of VSyncs preserved the image, and F9 disabled the stage patch. The separate 14-hook phase passed readback and F9 was disabled again.

GT3 entered original Arcade > i.LINK Battle. Guest handoff=1, ready=1, thread 21, heartbeat **33 -> 111**, generation **3809576920**. One post-install PINE-published PFWE STATUS event returned valid generation-bound ACK ID 1 and **exact 76-byte native game effects**. After disconnecting PINE, a new independent client observed the same registered handler and generation, heartbeat **238**. The owned research VM, hub and Xvfb exited 0/0/0. No PINE guest writes occurred **during installation**.

## Live experiment 2: 43 original-state checks at VSync execution

A second fresh original GT3 disposable instance prepared the *same* native adapter and hook inventory. This stronger stage encoded **43 original 32-bit conditions** from allocator metadata, original hook words, original executable anchors and all five original native pre-link fields. It expanded the preconditions into **87 halfword D-code checks per group** (including the one-shot sentinel), each failing condition skipping all remaining commands in its group; every skip fit PCSX2's 8-bit limit. The 695 EXTENDED EE writes were partitioned into **five guarded groups**, 163 write commands maximum per group. The first adapter instruction was again committed last. The patch contained **1,130 commands**, and PCSX2 loaded it through F9, without PINE installation writes.

All 695 code/heap words were verified. After an additional 1.5s of active VSyncs the linked image remained exact; the stage patch was disabled. All 14 original hooks then passed their separate F9 reload and readback, after which the hook patch was disabled.

The real in-game i.LINK Battle again activated native handler **0x00AFC790**, handoff=1, ready=1, thread ID 21, heartbeat **33 -> 111**, fresh generation **463380550**, fault=0. Post-install native STATUS callback ACK returned ID 1 with matching generation and exact native 76-byte status effects. A newly opened PINE client observed the same handler and generation at heartbeat **235** while PCSX2 remained running. After both observers disconnected, the experimental owned test harness shut down the VM, hub and Xvfb cleanly, **exit 0/0/0**.

The patch generator is preserved in research/gt3/pnach_vsync_stage.py (commit **603bf426**) and rejects wrong revision/layout, changed pre-link state, conflicting originals, overlaps, missing sentinel and oversized skip counters. Focused tests: **4/4 passed**, no default relay changes. Both source/test Git blob IDs matched the exact local tested files.

## Scope and safety decision

The D-code comparisons run on PCSX2's EE CPU thread at the VSync patch point, much closer to *commit time* than a PINE snapshot. The last-word sentinel stops ordinary repeated EE writes after successful completion. But this is **not** an all-or-nothing transaction: the 32-bit comparisons use separate 16-bit reads, a mismatch during later chunks could leave partial code without activated hooks, and unrelated IOP DMA/guest resources may still mutate. Critically, no safe non-owned recovery, authenticated savestate epoch, atomic guest heap allocation or error rollback is proven. The earlier complete-readback/TLB counterexample must remain part of the evidence.

Preserve the existing verified PFWE STATUS/ACK/replay implementation unchanged. Do **not** activate a production unowned installer or automatically attach to arbitrary running PCSX2 instances. Keep PR #38 draft; the next priority is an explicit guest-owned reservation/quiescence and safe abort/retirement contract, then two independent original GT3 consoles and real native multiplayer.

## Exact evidence

- Live once-guard script SHA-256: b3998456b8399dc65d6ddb6d74d7eb839b5ccbf570825f5b3972b0a7273c76b6
- Once-guard output SHA-256: 4a4848b4cf114609214cb28998c37fa6e7c53dd6631c30ac5fae1c01f1e575bf
- Once-guard emulator log SHA-256: 9171f8e36ac04c34e9b904ad6856ac1509800638f8170e6fb2e13585de298644
- Full 43-state script SHA-256: 9b81034f7fa12fecfa43953efbf5595b90cebf01f92c2241f94d65de94efda21
- Full 43-state stdout SHA-256: 8157cd9436e22aa25b3ed5779c5c341145327a9b14d6aa4f544625e1a46c8629
- Full 43-state emulator log SHA-256: 49e7c5ce439ca2e9dac8697cc7d02ab9d3edac467dce82304af3bd5648ff54f0
- Reproducible evidence ZIP: gt3_da02_native_vsync_guard_evidence_20261130.zip; SHA-256 **cba70900e26d77b3e050912370c8b36aceaaaac19296c168fa74290f24d3e808**. Contains no ISO or BIOS.
