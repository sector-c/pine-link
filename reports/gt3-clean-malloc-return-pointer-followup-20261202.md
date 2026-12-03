# GT3 controlled malloc return: December 2, 2026 follow-up

## Confirmed by local original-media test
A fresh stock PCSX2 2.9.129 run used the debugger at a real game-thread allocation boundary and entered CORE `malloc(0x8000)` at `0x0026C3A8`. A paused return-state screenshot recorded **`v0=0x009C4100`**. This matches exactly the payload pointer of a new 32 KiB block in the global `pdistd::Allocator`.

Saved PINE heap snapshots:
- `pre-controlled-malloc.json`: 43 blocks / 27 allocated; header `0x009C40F0` is an unallocated free block spanning to `0x01F00000`.
- `post-controlled-malloc.json`: 44 blocks / 28 allocated; header `0x009C40F0`, next `0x009CC100`, allocated markers `0xFFFFFFFF/0xFFFFFFFF`, payload `0x009C4100`, length `0x8000`.
- `post-clean-resume.json`: 72 blocks / 45 allocated; same exact header/payload with allocated markers and no chain errors.
- `arcade-turbo.json`: 86 blocks / 54 allocated; same exact header/payload with allocated markers and no chain errors.

The displayed `v0` is independently corroborated by the exact heap allocation header and the increase of exactly one block in the immediate before/after snapshot. This **resolves the return-pointer attribution mismatch** in the December 1 attempt and confirms a real newly allocated global-heap block.

## Still NOT proved
The latest screenshot `arcade-turbo.png` still shows a racing cinematic; it does **not** demonstrate that Arcade's actual menu has loaded, nor that an exit/reentry or i.LINK race occurred. In particular, the 3.5 MiB Arcade backing allocation is absent from these snapshots. The original emulator process had terminated when this follow-up inspected the exported evidence. The current test did not establish full menu lifecycle, guaranteed future ownership, or instruction-cache/dynarec behavior. Retaining an allocated marker across the screenshots is not a proof that a production runtime installer exists.

Unlike a cold-boot-only snapshot test, this involved intentional debugger register manipulation. Work remains to restore the complete CPU context and verify clean gameplay and an actual Arcade exit/reentry run. It does not justify merging the experimental adapter or replacing the existing relay.

## Next experiment
1. Reboot with a fresh disposable emulator session and a verified PINE socket, preserve full EE register state before altering it.
2. Use a distinct return breakpoint and step-confirm the original `malloc` return, including the exact return register and allocation-header match.
3. Restore all registers and the genuine interrupted call path; verify no guest TLB/memory faults.
4. Navigate the actual Arcade menu, validate its 3.5 MiB backing block, exit to title, and reenter, recording the distinct 32 KiB block's allocated markers at each point.
5. Only after that, test the installed adapter's execution coherency.

No main or relay modifications.

> **2026-12-02 follow-up: the Arcade lifetime check was subsequently completed.** A later test recovered the same still-running emulator with GT3's `malloc`-returned 32 KiB block at `0x009C4100`; it then *visibly* entered Arcade, exited to title and entered Arcade again. All three live PINE heap snapshots show the block marked allocated; the temporary 3.5 MiB Arcade backing allocation was present, absent and present, respectively. The two Arcade address-chain SHA-256 fingerprints match. See `reports/gt3-global-malloc-32k-arcade-cycle-verified-20261202.md`. The previous “not proved” wording below describes the **earlier** test stage, not the updated result. Automatic installation and code execution remain unverified.
