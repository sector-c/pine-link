# GT3: live fileless late allocator bootstrap using only two CORE padding spans (2026-12-02)

**Verified research milestone:** Original unmodified GT3 USA v1.10, stock PCSX2 2.9.129, original ISO and BIOS, private disposable emulator profile, **no user pnach, EnablePatches=false, no pause and no boot-time reservation**. While **I.LINK Battle was visibly highlighted**, the host uploaded 7 + 8 verified MIPS words to two original after-return CORE padding regions via PINE and changed the original i.LINK JAL in RAM. Selecting I.LINK made GT3's own `memalign(64,0x8000)` return a game-allocated 32 KiB block. **No borrowed 1 KiB frame-buffer stage was used in this run.**

## Exact gate and source

The source and original-media preflight were already preserved in [`research/gt3/late_native_allocator_gate.py`](../research/gt3/late_native_allocator_gate.py) (Git blob `02bc0dad733d378cc795d51df04c7dbff8dde20a`) and [`research/gt3/guest/late_native_allocator_gate.S`](../research/gt3/guest/late_native_allocator_gate.S) (blob `766bca3e9863de330a2d5c85c3b3beefe3321f50`). The actual original decoded CORE, SHA-256 `e7a00af1e924711e2441c9c0c00ad3a1f4b3f8b251cafac644a94d059abf3645`, passed the source's original-image admission check. This is a newly compiled candidate, not the original lost gate.

- Head: seven 32-bit words at `0x00285824..0x0028583F`. The last word at `0x0028583C` is initially zero **data**, holding the returned pointer. Head SHA-256: `41b867ebe4201e903f2c1253df71665106ac38f46b55c1120364bdffe1f32eed`.
- Body: eight 32-bit words at `0x0028E760..0x0028E77F`. Body SHA-256: `21bcb14f7ecffbe0a2ead549b54ff7fd64dbdc20c4cc7581890d9e11ec9a23dd`.
- The original i.LINK dispatch `0x001152CC` was `0x0C0453F0` and its delay slot at `0x001152D0` was `0x0200202D`. The host changed **only the JAL** to `0x0C0A1609`, preserving the delay slot. Original `runILink` target `0x00114FC0`; original GT3 `memalign` `0x0026C428`.
- The tiny guest code checks whether a pointer was already stored; on first i.LINK entry it calls original `memalign` with alignment 64 and requested size 32768, records `v0` at the reserved padding data word, restores the original return address/argument and continues to `runILink`. On later entries the code is designed to skip reallocation. **Repeated-entry correctness is offline-tested, not live-qualified in this run.**

## Chronological live evidence

- **t=3.32s:** PINE owned Unix socket was matched to the freshly launched PCSX2 process; identity `PBPX-95503 / 8AA991B0 / 1.10`, running.
- **t=9.73s:** original heap initialized at `0x004B2C10`, original heap boundary `0x004B2C0C`, i.LINK original JAL and delay slot verified, both original CORE padding spans originally zero.
- **t=50.78s:** GT3 actual Arcade GUI visibly highlighted **I.LINK Battle**.
- **t=51.33s:** host uploaded/verified seven original CORE head words plus eight body words; no boot patch or frame-buffer upload. Uploaded the i.LINK JAL redirect via PINE and verified its readback. Pointer word initially zero.
- **t=53.31s:** ordinary controller Cross input on i.LINK.
- **t=58.58s:** PINE observed **`0x01D205C0`** in guest-written pointer data word `0x0028583C`; allocator Rep at `0x01D205B0` had `next=0x01D285C0` and `prevFree=nextFree=0xFFFFFFFF`. This proves a genuine game-owned 32 KiB native allocator block at that instant; the host did not manufacture the pointer or change allocator metadata. Original game remained visually responsive and returned to Arcade Mode.
- **t=63.65s:** explicitly owned emulator disposed. It required a forced SIGKILL after graceful termination deadline (exit code -9), so normal graceful shutdown is not claimed.

The test used the user's original complete GT3 ISO at an existing path, without ISO copies or modifications. The private profile had `EnablePatches=false`, `EnableCheats=false`, `EnablePINE=true`, and no user-provided `.pnach` files. PCSX2's log noted it **found** three built-in GameDB patches but separately said compatibility patches were **not enabled**; detected does not mean externally supplied or applied.

## Separately verified relocation

The new [`late_allocator_relocation.py`](../research/gt3/late_allocator_relocation.py) (source `0857edddc4b6ef001768cca91638c8f6a476fb85` Git blob) built the 1,792-byte native late-PFIM adapter at this **actual live** pointer `0x01D205C0`, yielding entry `0x01D20910`, mailbox `0x01D215C0`, stack `0x01D235C0`, SHA-256 `cf8ef9c725401391797a56d31c1922a94b0ae87992f71994b70c5b59587547a7` and a 13-site relocated original hook manifest. **That adapter was compiled offline but NOT uploaded or executed in this compact-gate live run.**

Focused regression suite: **21/21 tests passed** (`tests.test_gt3_late_native_allocator_gate`, `tests.test_gt3_fileless_ilink_native_malloc_candidate`, `tests.test_gt3_late_allocator_relocation`) with the original CORE provided privately through `GT3_ORIGINAL_CORE_DECODED`. Original candidate Git blob IDs were checked against the independently compiled local copies.

## Remaining production gates

The two original CORE after-return padding spans are strongly supported by exact original bytes and negative direct-branch/literal scans, **not formally reserved/owned storage for third-party code**, and PINE hot write of original instruction while the EE recompiler runs has only case-specific success evidence. No native guest installation transaction has been relocated to the new allocation. No host relay mailbox for that dynamic address was attached, no PFIM/PFIS exchange, no second live i.LINK selection after pointer publication, no exit/reentry or savestate fault test, and no results-screen test.

Next: prepare a dynamically linked guest 13-site installation transaction and corresponding native host layout for the owned pointer, replace host original-code writes with an explicit guest-side installation operation, read back & verify all 13 original hook sites, check no clobber of the two CORE spans, then test a pair of clean stock emulators with no pnach through i.LINK discovery and race. Keep the previously qualified fixed-reservation no-pause route and main's pause-gated route unchanged. This report certifies **fileless native allocation only**, not a production-ready complete multiplayer setup.

## Preserved experimental evidence

The local disposable run is packaged as `gt3-pr81-compact-fileless-allocator-live-20261202.zip` (SHA-256 `828cdf13f85c3cc11e9f78b7c7d6970f3997c97a415f49b6e2951dbdef6e8401`; 928,582 bytes). It includes the complete event trace, actual before/after I.LINK menu screenshots, original gate assembly, offline compiler/verification code and regression log, a private-path experiment runner and an internal per-file hash manifest. It excludes the private ISO, BIOS and emulator binaries. The evidence ZIP is a conversation artifact, not part of the repository source tree.

For comparison, the older fileless route using 1,024 bytes of temporary original frame-buffer staging is independently documented in [`gt3-fileless-ilink-native-malloc-live-20261202.md`](gt3-fileless-ilink-native-malloc-live-20261202.md), with exact compiled source [`fileless_ilink_native_malloc_candidate.S`](../research/gt3/guest/fileless_ilink_native_malloc_candidate.S). The compact 7+8-word gate is preferable as a research direction because it eliminates that large borrowed scratch buffer. Neither route is enabled by default.

## Same-session second-entry follow-up, independently reproduced

A **second clean unpatched disposable guest** repeated the late compact CORE head/body upload after I.LINK was already highlighted. At t=58.61s the original game had created the exact same valid 32 KiB block address `0x01D205C0` and matching allocator header. At t=60.54s an additional original controller Cross was issued without restarting or reinstalling the guest, and at t=64.81s the PINE read showed the **same pointer `0x01D205C0`**, still marked allocated by GT3's native Rep header. No second allocation pointer or block corruption was observed. This is live support for the gate's **one-shot allocation / repeat-entry skip**, alongside its offline test. The screenshot after second entry showed **Super Speedway track selection**, not a connected i.LINK settings/Compete screen: no dual-console session, transport, race or correct complete i.LINK UI lifecycle is claimed. At t=69.88s owned PCSX2 process was forcibly terminated (exit -9).

Preserved both clean compact-gate runs in `gt3-pr81-compact-fileless-native-malloc-repeat-20261202.zip`, SHA-256 `03bb316dc3978917ea73f3f686839e357153c1a85f6bf47b3f0d237ddee0eb5d` (1,414,908 bytes). Bundle includes both traces, actual I.LINK and later track-menu screenshots, exact source/runner/tests and per-file SHA-256 manifest. No copyrighted original ISO, BIOS or emulator binaries. This new follow-up confirms **one owned block remained live through two consecutive inputs**, not persistence across title/Arcade exit, reset or race.
