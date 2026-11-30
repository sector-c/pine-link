# GT3 DA02: live PINE payload, native guarded activation

**Date:** 2026-11-30. **Scope:** stock PCSX2 2.9.129 Linux, original GT3 USA 1.10, independently launched **owned disposable** research VM; no Cabinet Manager, no production installer.

## What this tested

Does the original, already verified 2,736-byte generation-bound PFWE STATUS-ACK adapter actually run when **PINE writes the full guest code image** and stock PCSX2's F9 patch loader applies **only** native heap reservations and hooks? This is not the existing .pnach-only code-stage experiment.

The original strict GT3 code, heap, primitive, prelink and 14-hook preflight was reused. While the VM was paused, PINE wrote **2,736 bytes** to an unused zeroed native arena at `0x00AFC440`, in verified 512-byte chunks. The full code readback matched and **all 11 native heap metadata sites and all 14 original hooks remained unchanged**. No adapter code had yet executed.

After normal UI resume, a guarded native F9 Reload Patches pass installed **only the 11 allocator metadata words**, with **176 per-pass halfword preconditions** on the CPU-thread patch path. All 11 words and the unchanged PINE code were verified. The patch file was removed and F9 reloaded. A separate F9 pass installed **only the 14 original native integration hooks**, with **176 CPU-thread halfword preconditions** on original hook values, reserved heap fields, game anchors/prelink state, and sampled PINE code. The complete code and hooks read back exactly after F9 was disabled. This two-phase activation is **not atomic** and is **not a proven guest heap lock**.

Using actual GT3 Arcade > i.LINK Battle, the registered PFWE handler changed from `0x0026E5C0` to `0x00AFC790`. Guest handoff/ready both became 1, resident thread ID **21**, new generation **1075586683**, heartbeat **33 → 111**. The unchanged original PFWE implementation then handled a real native STATUS callback through its mailbox: returned ACK ID **1**, returned generation **1075586683**, fault **0**, event state **0**; GT3's original **76-byte native status block exactly matched the callback payload**. Another independent PINE client reconnected after the original disconnected, observed the same handler/generation and heartbeat **238**, with the emulator still alive. The disposable test VM, hub and Xvfb were subsequently disposed by their owning harness; all process exit codes **0**.

The first trial successfully transferred PINE code and reserved the heap, then stopped **before hook writes** because the **test harness itself** asserted old heap metadata rather than the already-updated values. This was corrected before the successful independent run. No guest failure is inferred from that assertion.

## Exact live evidence

Archive exported with the original, reproducible harnesses and native/live logs but **no game, emulator or BIOS binaries**: `gt3_da02_pine_payload_guarded_activation_20261130.zip`, SHA-256 `6fab702165136025f5aef1d6b7663adcb58b6079efadfd2a4ce4713924eb79fd`.

- Successful script SHA-256: `513b381536ad1690e7f449e019540dbd1a944db5a67ac0fc8d1925e367bbe924`.
- Successful live output SHA-256: `6ea865b7955d348109f4d6bb366f9315e0f24dbfd87e88249f11a784ef5674b6`.
- Native PCSX2 log SHA-256: `d0943600e4279848dc767d76bfcdaf0fcdfdf2e4bc4a108ced9ab55438b2ec93`.

The harness inherits one misleading `STOCK PNACH-ONLY...` message from its earlier reference; the actual verified PINE write path is recorded in the source, `PINE STAGE DISPOSABLE PAUSED GUEST` log line, and .pnach phase contents. No production PFWE, acknowledgement, replay logic, GUI or discovery code was changed and no unchanged offline regressions were rerun.

## Decision and remaining boundary

**Qualified in this one controlled experiment:** PINE can stage the entire unexecuted 2,736-byte adapter image under the disposable VM's observed pause; subsequent stock EE CPU-thread activation can execute that image, hand over PFWE, acknowledge native STATUS with exact game-side effects, and retain guest continuity across observer IPC reconnect.

**Still unqualified:** exclusive continuous pause/IOP quiescence; a guest-owned atomic native heap reservation and commit; safe arbitrary-time direct PINE writes into already-executing code; patch-load/guest reset race, process continuity vs trusted VM epoch; rollback/hot-free of a partially patched guest, pending PFIM/PFIS/PFWE traffic and real two-VM multiplayer. Earlier independent full-patch TLB-miss counterexample remains relevant. Do **not** enable automatic independent writable installation or merge PR #38 based on this experiment.

**Next work:** a minimal **guest-owned reservation and single-use activation bootstrap** at a PCSX2-supported safe boundary, taking its payload and generation over PINE. Reduce the remaining 11+14 F9 edits only after verifying bounded guest quiescence, code integrity and failure-injection rollback. The long-term goal is PINE transport without mandatory user-managed .pnach files. Keep PR #38 draft.
