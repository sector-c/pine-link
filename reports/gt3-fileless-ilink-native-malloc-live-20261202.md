# GT3 USA 1.10: fileless late i.LINK guest execution and native malloc (December 2, 2026)

**PASSED, research-only:** A fresh, stock PCSX2 2.9.129 instance booted the user's untouched complete USA v1.10 GT3 ISO **with no user .pnach, disabled PCSX2 compatibility patches, no pause/debugger, and no boot-time heap reservation**. While the visible Arcade I.LINK Battle item was highlighted, PINE uploaded a guest-side MIPS routine and changed one original RAM callsite. Selecting i.LINK executed that code, called original GT3 `memalign(64,32768)`, and returned a genuine 64-byte-aligned native-owned 32 KiB block. The game returned to the Arcade menu. This is a previously missing proof for the **late allocator-based route**, not a full networking installation.

## Exact independent observations

- Original PINE identity `PBPX-95503 / 8AA991B0 / 1.10`, VM running, Unix socket owner PID matched the newly launched disposable emulator; original initialized native heap base `0x004B2C10`, original `i.LINK` dispatch `0x001152CC=0x0C0453F0`, untouched branch-delay slot `0x001152D0=0x0200202D`. Existing game ISO and emulator executable were never rewritten or duplicated for the test.
- The disposable profile's `EnablePatches=false`, `EnableCheats=false`, `EnablePINE=true`; `patches/` contained **no user .pnach**. PCSX2's log noted detection of three GameDB compatibility patches and explicitly warned compatibility patches were **not enabled**. Do not interpret the diagnostic detection as an applied external patch.
- At 52.82s the original GUI visibly highlighted **I.LINK Battle**. The host verified the temporary scratch at `0x0049ED40` was zero, uploaded the linked 1,024-byte MIPS guest `stage0` by PINE with full byte-for-byte readback, then wrote a single JAL at original `0x001152CC` to `0x0049ED40` (`0x0C127B50`). The code reproduces original caller state and continues to original `runILink` at `0x00114FC0`. No host calls to GT3 malloc or host writes to GT3 allocator metadata occurred.
- At 55.03s an ordinary controller Cross selected i.LINK. At 60.31s the guest-published status was **2** and the return pointer was **`0x01D205C0`**; linked guest data marker `GT3A=0x47543341` remained intact.
- The native allocation `Rep` at `0x01D205B0` had `next=0x01D285C0` (exactly pointer + `0x8000`), and `prevFree=nextFree=0xFFFFFFFF`: **32 KiB allocated by the real GT3 global allocator**, not an unowned free hole. The displayed Arcade menu remained responsive after the original runILink returned.
- The guest status and pointer were observed through read-only PINE after the controller input. The pointer was *not* written by the host. Actual owned PCSX2 process was terminated after the research experiment; it required SIGKILL after graceful termination attempt, so this does not qualify graceful teardown.
- The pre-existing no-pause resident networking guest was **not** installed, no original 13-site hook transaction was executed, and no PFIM/PFIS racing traffic was attempted.

## Additional fileless entry-point controls

Two separate disposable, fresh, pnach-free original GT3 instances independently executed a seven-word `PINE` marker shim inside original CORE padding at `0x00285824` via an in-RAM PINE-installed i.LINK JAL:

1. **Early staging, at original heap initialized state (8.45s):** marker at `0x0028E77C` remained zero before selecting i.LINK, then became `0x50494E45` via guest instruction execution. The original game returned to Arcade Mode.
2. **Late staging, after i.LINK was visibly highlighted (52.51s):** identical new guest-side marker after ordinary Cross input. This specifically establishes a *late* hot i.LINK entry in one stock PCSX2 EE recompiler run, not merely patch delivery before any menu code was JITted.

The seven-word marker gate is **not** the original lost permanent readiness gate. It performs an observable store and then jumps to original runILink. It proves PINE-only entry into uploaded code without a pnach in the tested menu state. One earlier harness attempt selected Load Garage instead of i.LINK and produced no marker; this is a controller harness error, not a failed entry test.

## Offline relocation already tested with the new live pointer

`research/gt3/late_allocator_relocation.py` rebuilds the 1,792-byte native adapter for arbitrary **allocator-owned** 64-byte-aligned 32 KiB base addresses, and derives 13 dynamic hook replacements without touching the original early SIF binding site. With the *new live pointer* `0x01D205C0`, offline linking passed: native entry `0x01D20910`, mailbox `0x01D215C0`, stack `0x01D235C0`, adapter SHA-256 `cf8ef9c725401391797a56d31c1922a94b0ae87992f71994b70c5b59587547a7`; 13 original-site entries derived. The guest transaction and host relay **are not yet dynamically relocated**, so this is not a complete allocator-native multiplayer installer.

The audit independently replayed the earlier user-supplied three Arcade-cycle snapshots: the previously debugger-mediated block at `0x009C4100` stayed allocated through Arcade -> Title -> Arcade while the menu subheap `0x009CC140` disappeared/reappeared. Its original three chain SHA-256 fingerprints matched exactly. Eight new ownership/relocation tests plus nine existing one-shot native-alloc tests passed together (17/17).

## Critical limits and next qualification

**The temporary 1 KiB staging area `0x0049ED40..0x0049F140` is an originally empty, inactive game buffer, NOT an exclusively owned allocation.** Runtime staging there is a controlled disposable experiment; another game subsystem could write it concurrently. PINE patching an original callsite while a recompiler is active is not generally atomic or universally cache-coherent. No proven safe cleanup/rebind, long-lived guest state after i.LINK, save-state/reset handling, peer synchronization, repeated races or results. Do not expose this as a production option yet.

Next engineering tasks: (1) replace the borrowed staging buffer with proven reserved/owned guest code space or a tightly bounded reversible bridge and verify no concurrent guest access; (2) dynamically link the 13-site **guest transaction** and host mailbox layouts at the actual native allocation pointer; (3) have the guest own instruction writes/cache flush, with a fail-closed one-shot readiness gate, without host rewriting original hooks after entry; (4) test both owned original stock PCSX2 guests in one cohort from no patch through PFIM/PFIS, then repeat/exit/reset safety. Preserve the independently working PR #81 pre-heap gate path and main's pause-gated path unchanged.

Original ISO, BIOS, emulator binaries and private memory snapshots are not committed. The original research MIPS code and source trace are preserved in the separately generated evidence ZIP; its path and checksums should be retained with this report.
