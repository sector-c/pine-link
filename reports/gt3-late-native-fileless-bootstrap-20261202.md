# GT3 USA v1.10: late, fileless native-allocator bootstrap candidate (2026-12-02)

**Research milestone: compiled exact-size gate and actual stock PCSX2 no-patch RAM staging passed. Native `memalign` execution from this new gate is NOT yet established.** The existing cold-boot no-pause path and main are unchanged.

## Why this design

The original global heap (`0x004B2C10..0x01F00000`) is initialized by GT3, and native `memalign(64,32768)` at `0x0026C428` already returned owned allocations in earlier experiments. The prior one-console native-allocation proof temporarily borrowed a 1 KiB inactive frame buffer for executable stage-0; that buffer was not proven exclusively owned. The separate Arcade-cycle trial demonstrated that a genuine 32 KiB global-heap allocation survived exit and reentry, unlike Arcade's separate 3.5 MiB temporary backing block.

The new candidate eliminates the 1 KiB borrowed executable stage and attempts an allocation only when the player selects Arcade i.LINK Battle. It does **not** yet eliminate all changes to guest code: it requires a tightly restricted live PINE write to two known original CORE padding spans plus one original dispatch JAL. The GT3 ISO, PCSX2 executable and persistent user settings are not modified.

## New compiled first-stage

| Region | Original GT3 USA 1.10 | Candidate |
|---|---|---|
| CORE first gate | `0x00285824..0x0028583F`, 28 zero bytes after return | 24 bytes of instructions; 4-byte mailbox at `0x0028583C` |
| CORE body | `0x0028E760..0x0028E77F`, 32 zero bytes after return | 32 bytes of MIPS guest code |
| Original Arcade i.LINK dispatch | `0x001152CC = 0x0C0453F0`, delay `0x001152D0 = 0x0200202D` | one experimental `JAL 0x00285824` (`0x0C0A1609`) |
| Original allocator call | `0x0026C428` | `memalign(64,0x8000)` through the game's real implementation |

The new dispatch happens to target the **same seven-word CORE cave** described in the recovered historical transcript, but the resulting bytes and purpose are different. These are not recovered historical gate instructions.

The gate preserves GT3's original `a0=s0` argument and restores the exact original return address before tail-calling `runILink=0x00114FC0`. It uses only caller-saved temporary registers and relies on standard callee-saved `s0` preservation by the original `memalign`. Its nonzero mailbox guard bypasses any repeated allocation on a subsequent i.LINK selection.

Compiled SHA-256: head `41b867ebe4201e903f2c1253df71665106ac38f46b55c1120364bdffe1f32eed`, body `21bcb14f7ecffbe0a2ead549b54ff7fd64dbdc20c4cc7581890d9e11ec9a23dd`. Compiler/linker outputs were constrained to the precise original padding sizes. The head and body compilation, branch targets, original return ABI, repeat-entry guard, null allocation behavior and historical native allocation-header validation are covered by eight new offline tests.

## Original CORE qualification

The supplied private decoded original CORE (SHA-256 `e7a00af1e924711e2441c9c0c00ad3a1f4b3f8b251cafac644a94d059abf3645`) passes the admission checks: original dispatch/delay; original memalign prologue; two zero-filled original cave spans each after a function return; no aligned direct branch or exact literal pointer into either span. A superficially appealing third 24-byte zero span at `0x00272ED4` **was rejected because an original game loop branches into it**. Static scanning does not prove absence of computed pointers, indirect jumps or unexpected use of padding.

Regression command: `GT3_ORIGINAL_CORE_DECODED=/path/to/private/core.decoded python -m unittest tests.test_gt3_late_native_allocator_gate tests.test_gt3_native_heap_experiment tests.test_gt3_native_heap_general -q`. **22 passed** locally, including eight new late-entry tests. The original CORE-dependent tests skip when the private decoded image is unavailable.

## Stock PCSX2 live staging observations

Two bounded, sequential, explicitly owned single-console trials ran with stock PCSX2 2.9.129, original USA v1.10 ISO, separate disposable configurations, cheats and patches disabled, and **no pnach**. Both trials admitted original GT3 identity and initialized unshifted heap base `0x004B2C10`, uploaded the 28+32 candidate bytes through PINE with byte-for-byte readback, then wrote the one JAL at `0x001152CC` last and verified its original delay slot was unchanged. PCSX2 was never manually paused.

The original game continued presenting its real title and attract/Arcade visuals. Both runs ended without a screenshot-confirmed i.LINK selection and the mailbox at `0x0028583C` stayed zero. The first run ended at approximately 144 seconds; the second at approximately 275 seconds with no confirmed allocation. Both disposable PCSX2 and Xvfb children exited after bounded termination. **No successful call to `memalign`, owned pointer return, executable guest function entry, networking adapter installation or PFIM/PFIS traffic can be attributed to this new path.** Do not infer PCSX2 JIT invalidation from PINE readback or game responsiveness alone.

The source/test/diagnostic runner and second trace are preserved in downloadable `gt3-late-native-fileless-research-20261202.zip` (SHA-256 `cb7c9deeed417299fdba60fcf0308eda42b81f2fb2e8ad323e06ffcc7b26ad44`; trace SHA-256 `48722849c54485c9e34a2ea9a7b3ac29f8336c1254560b735d356a3c8ac7d6c0`). No copyrighted original ISO, BIOS, emulator executable or savestate is in the archive. The diagnostic live runner is research-only and **not part of normal PiNE.LINK startup**.

## Remaining engineering gates

1. Prove GUI-confirmed Arcade i.LINK selection and a new 32 KiB native allocation with header/linked-chain verification in a fresh **unpaused** stock PCSX2 guest, with exact process/socket ownership, original-code signatures and zero startup patches. Also show a subsequent i.LINK selection does not leak a second allocation.
2. Characterize host-written original i.LINK JAL execution under PCSX2's EE recompiler and cache; the first-stage PINE hook can remain unseen by JIT despite correct readback. Any fault must dispose the owned guest, never attempt live rollback using stale memory.
3. Relocate the fixed-address 2,468-byte adapter and its mailbox/transaction to the runtime allocator-returned base. The current successful no-pause transport still assumes the boot-reserved address; do not paste it at a variable base unchanged.
4. Audit the small CORE code caves for runtime/indirect uses; demonstrate persistent ownership through Arena and two i.LINK race lifecycles. No native `free` while guest code or workers may be in flight.
5. Integrate as an explicit, owner-managed, opt-in experiment only after single-console execution, then fresh two-console PFIM/PFIS and results/reentry verification. Keep the existing boot-gate no-pause experiment and main's pause-gated production startup unchanged.

**Do not merge PR #81 into main as a fileless no-pause production feature until the live execution and relocation gates are satisfied.**
