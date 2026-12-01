# DA02: two native adapter generations in one stock PCSX2 process

**2026-11-30. Controlled, owned disposable GT3 USA v1.10 / stock PCSX2 2.9.129 Linux research. Not a production non-owning installer.**

## Native cycle 1

Without Cabinet Manager, one isolated scratch-profile stock PCSX2 VM was started independently. An exact read-only original-code/heap preflight built the unchanged opt-in 2,736-byte PFWE STATUS-ACK guest at 0x00AFC440, with 11 native heap edits, 684 code words, and 14 original integration hooks. The test overrode all PINE installation writes to raise. PCSX2's built-in F9 reload applied phase 1's 695 EE words; code and heap readbacks passed. The patch was removed and F9 reloaded. Phase 2 applied the 14 hooks through F9; hooks were verified, the second patch was removed and F9 reloaded. GT3's real i.LINK Battle menu activated the handler 0x00AFC790, guest handoff and ready became 1, native thread 21, heartbeat 33 to 111, generation **4230482382**. One separately published PFWE STATUS callback was acknowledged as ID 1 for generation 4230482382, fault 0; the game's 76-byte native status exactly matched the payload. Installation used NO PINE guest writes; only post-install callback publishing did.

## Native F8 reset with process/socket continuity

Original PCSX2 process PID **19280** and Unix socket inode **1317528** survived the real F8 VM reset. Adapter code and generation disappeared. The original PINE client was closed; a **new PINE client** observed the original GT3 USA 1.10 executable and handler again. An earlier trial had rejected premature preflight before native driver initialization. In the successful trial, the harness waited for the *entire original pre-link watch tuple* **(0, 9753904, 0, 0, 0)**, original executable anchors, and original handler before stopping the VM for another read-only allocation preflight. The strict original-state checks were not bypassed.

## Native cycle 2, fresh generation, stale callback rejection

A fresh native candidate was selected at **0x0098EF00**, a different arena from cycle 1. The new opt-in binary used generation **929183406** and handler target **0x0098F250**. The same two F9 stages applied 695 code/heap words then all 14 original hooks, without any PINE installation writes. After GT3 again reached its own i.LINK Battle menu, handoff=1, ready=1, thread 21, heartbeat 26, generation 929183406, fault=0. One new-generation PFWE STATUS event returned ACK ID 1 and exact native status bytes.

The harness then deliberately published a different event with sequence 2 but the **obsolete cycle-1 generation 4230482382**. The new resident returned **fault=4**, kept last acknowledged ID 1 and the callback mailbox occupied, and left the previous valid 76-byte native status unchanged. There was no retry, speculative recovery, or attempt to free guest code. The PID and socket inode remained unchanged across both cycles. Closing the final PINE client left PCSX2 alive. The separate, owned disposable test process, hub and Xvfb were later shut down normally (exit codes 0/0/0).

## Source audit: supported PCSX2 installation boundary

Exact PCSX2 2.9.129 source, not an inferred external API:
- pcsx2/Hotkeys.cpp: F9 ReloadPatches uses Host::RunOnCPUThread.
- pcsx2/VMManager.cpp: Internal::VSyncOnCPUThread invokes Patch::ApplyVsyncPatches.
- pcsx2/Counters.cpp: VSyncStart calls Internal::VSyncOnCPUThread.
- pcsx2/Patch.h: patch place 1 executes continuously at VSync until removed; place 0 runs on initial game load.
- pcsx2/Patch.cpp: patch EE word operations invoke IdempotentWrite32.
- pcsx2/Memory.cpp and common/MemoryInterface.cpp: idempotent write compares previous value, then calls memWrite32 if different; this is NOT an atomic CAS with the earlier external PINE preflight.

This gives a stock **EE CPU-thread patch application path** and direct experimental evidence of executable adapter activation. It does not prove transactional heap reservation, IOP concurrency exclusion, safe rollback after partial installation, trusted reset identity during state rewind, or automatic safe arbitrary-time hot-attach for non-owned user VMs. Previously demonstrated PFWE ACK/replay code was not changed. Do not enable production automatic installation or merge PR #38 on this evidence alone.

## Reproducibility

Full logs, exact harness and stock emulator log archived as **gt3_da02_stock_reset_restaging_evidence_20261130.zip** (SHA-256 **520e1d2f37ba5930e1c22444070fe13e15cd302a1f2a435b6ef4fce7854e3b5a**). Individual SHA-256: script 7784b1c7bd22c6195b345d699162a982ba5ed4621505af3a5ccc4c5e862003fe; live log 111cfda4df2bb49b1aa4e7689d8b06a3a7d6b107e281c9de33e61b4fcc504232; stock emulator log e0289e55acfe1eee0882d93752b24ce9d83d60d3df8ce916b8603391de38e2ff.

**Next DA02 gate:** safe non-owning installation admission and recovery with pending RPC reconciliation, then actual two independently launched GT3 instances through the common PiNE.LINK hub. Keep PR draft.
