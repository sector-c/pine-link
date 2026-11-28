# GT3 stock EE recompiler: no-staging small-gap native allocation and real i.LINK pass-through

Date: 2026-11-28 UTC. **Disposable research, not a product installer.**

## Recompiler heap geometry discovery

A read-only paused stock GT3 EE-recompiler sample on a disposable PCSX2 2.9.129 VM (PINE 28050) reported the original US 1.10 identity, native heap from 0x004B2C10 to 0x01F00000, and one giant terminal **free** Rep at `0x004B2C60`. Its `nextFree` pointer was zero; aligning its payload to 64 bytes required a **16-byte header slide**, rather than the 32/48-byte detached free gap required by the first host allocator experiment. The VM was stopped with **zero** guest memory writes.

The independent paused host allocator source `research/gt3/native_heap_general.py` now models this exact small-gap behavior of the documented original `pdistd::Allocator::alignRepStart`: relocate the 16-byte Rep header, link the address-chain predecessor to the relocated header, split the trailing free Rep and update the free-list head. It also supports already-aligned gap-zero allocations and strictly validated later free-list candidates. Tests cover 16-byte header sliding, gap-zero, internal free-list splitting, duplicate/invalid links, stalled writes, and rejection of old snapshots.

A **fresh paused-only live EE recompiler trial (PINE 28052)** allocated 32 KiB with **10** host metadata writes at `0x004B2C80`, verified the native allocated Rep, then restored all ten modified metadata words **before ever resuming the VM**, resumed stock GT3 successfully and terminated the disposable VM. No borrowed executable buffer, code installation or SIF hook occurred in 28052.

## Full real-menu call-through in EE recompiler, PINE 28053

On another independent stock GT3 USA 1.10 disposable recompiler profile with compatibility patches disabled:

- The generalized checked paused allocator reserved a 64-byte-aligned **32 KiB** native heap block at **`0x004CED80`**, without any unowned executable staging buffer and without modifying the game's original `malloc` instruction.
- The host compiled the **original adapter plus audited 11-site original-SIF pass-through trampolines** for the returned native heap base. The 1,472-byte code was written only into the reserved arena.
- The eleven exact original game driver call sites were checked before modification, changed while the emulator was paused, verified, and then resumed. The game proceeded through original GT3 title screens to **Arcade Mode → I.LINK Battle**.
- Live counters were **`[1,0,0,0,0,1,0,1,0,1,0]`**: the same four driver call sites actually executed. These were `0x0026E8F0`, `0x0026EBF0`, `0x0026E8AC`, `0x0026EBB4`. The instrumented code returned to original `sceSifCallRpc` / `sceSifCheckStatRpc`, and **did not route game traffic through the network relay**.
- GT3 continued normally, but its live allocator head changed to **`0x01D28580`**; replaying the original heap allocation snapshot would now be unsafe.
- The host paused the VM, verified the eleven proposed JALs, restored **11/11 original JAL words**, verified all while paused, resumed and verified all eleven again. Original GT3 identity/status remained running. The disposable PCSX2 process and virtual display were then terminated.
- **No same-session native free** was attempted after the live trampolines, because stock PINE cannot guarantee no guest thread has an in-flight return address into the arena or synchronously invalidate JIT instructions. It was released only by termination of the disposable VM.

## Precise milestones and remaining release gates

| Gate | Result |
|---|---|
| No-borrowed-staging original-GT3 heap reservation under interpreter | Passed (PINE 28044) |
| No-borrowed-staging original-GT3 heap reservation under recompiler | Passed (PINE 28052/28053) |
| Real i.LINK game call-through under both EE interpreter and recompiler | Passed, 4/11 reached; 11 installed |
| Safe rollback of all original call-site words in paused and resumed game | Passed 11/11 |
| Normal guest-native `memalign` used in this no-stage path | **No**. This is host emulation of the allocator metadata, not native code execution |
| 11/11 real game call sites exercised | **No**, 4/11 observed |
| Guest in-flight code quiescence and JIT flush verified | **No** |
| Safe same-session adapter arena native free / hot menu reentry | **No** |
| Real multiplayer PFIM/PFIS/PFWE integration and race completion | **No** |

These results advance the previous borrowed-staging prototype, but a production installer still requires a synchronized native game lifecycle boundary and a guest-side quiescence/reaper mechanism, not merely successful PINE write readbacks. No proprietary ISO, BIOS, game executable or emulator binary has been committed.
