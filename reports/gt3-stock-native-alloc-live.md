# GT3 USA 1.10: stock-PCSX2 native allocation/bootstrap live experiment

Checkpoint: 2026-11-27 / 2026-11-28 UTC. **Reconstructed experiment**, not the missing historical bootstrap source. GT3 stays experimental and outside the protocol registry.

## Inputs and constraints

- User-supplied original GT3 USA v1.10 ISO SHA-256: `0946bb943a766d0afe057fbff5aa96132b16a797f3e3edc985a3b6d2f3afee0e`; extracted original CORE.GT3 SHA-256: `fdcea2aa43231873592adee0fb96499f2e40979e0269191af1eafcf95da12b0b`.
- User-supplied stock PCSX2 2.9.129 Linux AppImage, private BIOS and separate disposable profiles/sockets. Compatibility patches disabled. Original ISO, BIOS and emulator were not modified or committed.
- Native functions, independently cross-checked against the original core disassembly: global heap initializer `0x0026C228`, `memalign(align,size)` `0x0026C428`, global allocator `0x004A9EC0`, `Allocator::free(this,ptr)` `0x0026AD88` and libc `free` `0x0026C380`. The research decompilation lists equivalent 1.00 routines in `core/src/engine/pdistd/T532_heap.cpp`; independent 1.10 entry-point instruction checks are essential.
- PINE identity `PBPX-95503 / 8AA991B0 / 1.10`; only a local Unix socket was used. All guest writes were bounded to one original instruction `0x0026C3AC`, a 1 KiB temporary inactive frame buffer `0x0049ED40..0x0049F140`, and the first 28 bytes of an allocation after verifying its native allocator header.
- **The staging buffer is not proven exclusive.** This is a deliberately disposable one-shot live test, not an allowed production installation approach. PCSX2 was stopped after every run.

## Live native heap preflight (no writes)

On a stock GT3 boot, the global heap initialized from `0x004B2C10` to `0x01F00000`; heap size was `0x01A4D3F0`. The allocator object at `0x004A9EC0` reported the expected first/end/head/free-list fields. Several observed free Rep blocks were much larger than 32 KiB. The original 1.10 instructions at `0x0026C228`, `0x0026C380`, and `0x0026C428` matched the static core. Early PINE identity preceded native heap initialization, so live writes were not attempted before that gate.

## One-shot native allocation, execution and release

The recovered exact historical bootstrap script was *not* available. The new source file `research/gt3/guest/native_alloc_probe.S` is an **independent reconstruction**. The staging program saves general-purpose caller state, replays the original displaced malloc instruction, invokes the original `memalign(64,32768)`, stores the returned pointer, and resumes normal malloc. Host preflight requires an original matching instruction and a stable, zero-filled temporary buffer; the single instruction JUMP is written last.

The actual guest `memalign` returned **`0x0098EF00`**, aligned to 64 bytes. Its native 16-byte Rep header (at `0x0098EEF0`) contained `prev=0x0098EEC0`, `next=0x00996F00`, and `prevFree=nextFree=0xFFFFFFFF`: the block was allocated within GT3's heap, and the block span was 32,784 bytes including its 16-byte header.

After native ownership was confirmed, the host wrote a seven-instruction returnable MIPS marker function into the first 28 bytes **of that allocated block**. The guest bootstrap jumped into the allocation and returned; the marker `0x504C4132` (PLA2) was read back from the bootstrap mailbox. The bootstrap then invoked original `Allocator::free` before returning to original malloc. The allocated Rep header was no longer marked allocated on the host's readback (observed words all zero in the successful runs). The host restored the original instruction `0xFFB00000` and restored/read-verified all 256 words of the temporary buffer.

| Trial | PCSX2 CPU | Outcome |
|---|---|---|
| Initial native allocate/free | EE interpreter | 32 KiB native allocate and free returned; original hook and buffer restored |
| First allocated-code execution attempt | EE interpreter | PLA2 marker executed, but **deferred** free was not triggered again after game stopped calling malloc; guest modifications manually restored, disposable VM terminated (the allocation remained live until VM termination) |
| Revised immediate free | EE interpreter, PINE 28015 | Native allocate, execute PLA2, free and full readback restoration **passed** |
| Separate profile | EE interpreter, PINE 28016 | Same full sequence **passed** |
| Normal EE recompiler | EE recompiler enabled, PINE 28017 | Same full sequence **passed**; PCSX2 log recorded R5900 recompiler initialization and `EnableEE = true` |

One initial harness attempt was OOM-killed *before launch* because it tried to hash the 3.88 GB ISO in one read inside a 4 GiB memory limit. The harness was corrected to hash in 8 MiB chunks. That failure was not a game experiment.

### What the results establish

- The original game itself supplied a 64-byte-aligned 32 KiB heap allocation in a stock PCSX2 guest.
- A tiny guest routine was written to and **executed from that native-owned allocation**, and its marker was observed.
- The original game's free method was called and returned, with allocated markers cleared.
- The temporary single-site hook and staging bytes were both restored and verified by PINE readback.
- This worked in separate disposable interpreter profiles and in **one EE recompiler-enabled profile**.

### What they do NOT establish

- No native i.LINK menu lifecycle, PFIM/PFIS/PFWE routing, game-specific callback suppression or linked racing was exercised.
- The original unsupported staging region is **not exclusive**; no JIT invalidation guarantee was proven for *already-compiled* instructions merely because this one-shot recompiler experiment succeeded.
- No full relocatable adapter was installed or executed, no worker was started or deleted, and no complete hot-uninstall sequence was tested.
- No two-console *simultaneous* allocation, network session, long-running game stability or emulator reset/reentry was qualified.
- PINE memory readback alone is not a guarantee of instruction-cache coherence or safe host/guest concurrency. The experiment uses a disposable VM and fails closed.
- These experiments do not replace the exact historical 4 KiB bootstrap script, which is still unrecovered.

## Follow-up engineering gates

1. Replace the temporary unowned staging code with a rigorously qualified, reversible native entry point. The new proof demonstrates that the native memalign/free contract is viable, not that every hook is safe.
2. Extend the one-shot native-owned execution with the **full relocated adapter ABI**, worker stack and mailbox within the 32 KiB arena; verify all layout bounds and native owned header before any write.
3. Implement a guest-side controller that blocks new RPCs/callbacks, confirms worker dormancy and DeleteThread success, restores original code with appropriate EE cache synchronization, then releases the owned arena.
4. Validate repeated activation/deactivation, unexpected disconnect/reset and two simultaneous original GT3 sessions before racing or enabling GT3 in production.

The source, linker script and an explicit opt-in research runner belong under `research/gt3`; CI must build deterministic probe bytes but **must not attempt guest writes or distribute proprietary artifacts**.
