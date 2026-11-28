# GT3 stock USA 1.10: 32 KiB no-borrowed-buffer heap reservation and original i.LINK pass-through

Date: 2026-11-28 UTC. Branch: research/gt3-dynamic-install. **Disposable research trial, NOT production installation.**

## The distinction

This experiment used a **paused host-side transaction against GT3's native allocator metadata**, not a guest invocation of `memalign`. Its purpose was to avoid the previous unowned 1 KiB executable bootstrap. The host required a strictly verified original US 1.10 game identity, global allocator object, terminal free-list head, reciprocal linked-list relationships, a safe 64-byte-alignment split, and two stable paused memory snapshots before writing. It reserved 32 KiB in the *same game's native allocator*, then loaded diagnostic executable code **only inside that reserved block**. No borrowed executable staging buffer or original malloc hook was used.

This path is invasive host emulation of the game's own allocator and **has not been qualified under concurrent real allocator activity or for safe general installation**. The guest was explicitly paused for metadata writes and hook writes. PINE's ordinary writes do not guarantee JIT invalidation, atomicity or exclusivity. A paused metadata snapshot does not prove a thread could not hold a stale pointer.

## Stock PCSX2 2.9.129 live trials

- **28043, EE interpreter, paused metadata-only transaction.** In a fresh disposable stock USA 1.10 game, a checked terminal free block at `0x00FCF800` allowed a 48-byte alignment split. The host reserved a 64-byte-aligned 32 KiB arena at **`0x00FCF840`**, modified 11 allocator words, verified the native allocated Rep markers and free-list head, then **restored every original metadata word without ever resuming between allocation and rollback**. Resumed original GT3 ran. There was no guest code execution, no borrowed buffer, no claimed guest `memalign`.
- **28044, EE interpreter, full no-staging real menu pass-through.** A separate original GT3 guest was paused after initialization; the strict host allocator transaction reserved an aligned **32 KiB arena at `0x0098EF00`** (Rep at `0x0098EEF0`, new tail at `0x00996F00`). The host loaded the normal real adapter plus original-SIF-preserving per-site diagnostic trampolines (1,472 code bytes) into that reserved arena, confirmed all eleven original driver instructions, installed eleven JALs while paused, and resumed GT3. No temporary malloc code or staging buffer was patched.
- In 28044 the original UI navigated **Arcade Mode → I.LINK Battle**. Counters `[1,0,0,0,0,1,0,1,0,1,0]` prove **four** calls executed through the allocated code. The sites were CallRpc `0x0026E8F0` and `0x0026EBF0`, CheckStatRpc `0x0026E8AC` and `0x0026EBB4`. Trampolines preserved the original SIF call targets and did not relay network traffic.
- After this real menu activity, the allocator free-list head was **`0x01D28580`**, different from the head in the allocation-time snapshot. The original new tail at `0x00996F00` was now an *allocated* Rep of real GT3 activity. **Rewinding the earlier free-list snapshot would have damaged active heap structure**, so that was NOT attempted.
- The host checked the exact eleven proposed JALs, paused the VM, restored every original SIF JAL in reverse order, verified all eleven originals twice while paused, resumed stock GT3, and checked all eleven were still original on two subsequent reads. The original temporary-malloc instruction at `0x0026C3AC` was also unchanged. GT3 still reported the correct running identity. The disposable PCSX2 instance and X display were then terminated.
- **No same-session native free was attempted in 28044.** Even after restoration, there is no supported stock PINE API to attest that no game thread holds an in-flight return address into the previously installed trampoline code. Freeing that arena would risk use-after-free. The allocator reservation was reclaimed by stopping the disposable VM, not by a safe live native release.

## Acceptance state

| Gate | Result |
|---|---|
| 32 KiB allocation without borrowed executable buffer | **Passed** (paused host native-heap structural reservation; NOT game `memalign`) |
| Exact paused allocation metadata round-trip with NO guest activity | **Passed** (28043) |
| Executable code run from allocated block through real stock GT3 menu calls | **Passed**, four observed sites (28044) |
| Eleven scoped hooks installed, restored and remained original after resume | **Passed** (28044) |
| Native heap remains unchanged throughout guest activity | **False**, real GT3 allocations changed links |
| In-flight guest PC/return-address quiescence proven | **Not verified** |
| Same-session arena free after live hook use | **Not performed** |
| Original PFWE callback integration, active relay, simultaneous consoles | **Not verified** |
| Production-safe exclusively owned bootstrap and JIT coherence | **Not qualified** |

The existing `research/gt3/hook_transaction.py` restricts an opt-in hook transaction to **exactly** the eleven researched GT3 US 1.10 call-site instructions. The allocator experiment remains separate and must never be confused with a real native `memalign`/free execution. The correct next gate is a guest-side quiescence / execution safety interface that can prove no in-flight trampoline code remains before freeing native memory. Only then should original-game RPC redirection replace the diagnostic pass-through.

**No BIOS, ISO, emulator binary, modified game executable or proprietary data is included in this report.**


## Additional EE-recompiler attempt 28046: correctly rejected

An independent disposable PCSX2 2.9.129 stock EE-recompiler profile
(28046) was started with compatibility patches disabled to compare
the 28044 EE-interpreter no-staging experiment. It reached a valid
US 1.10 game identity and initialized global native heap, but
`native_heap_experiment.prepare` rejected its current free-list
geometry: **"free head must be a terminal free block with a successor"**.

**No native allocator metadata changes, guest code writes, SIF hooks or
guest execution were attempted in this rejected trial.** The failure
handler terminated the disposable emulator. The allocator transaction is
intentionally narrow: a safe result in the interpreter at one heap state
does not authorize a guessed allocation at another heap state. This
recompiler case is **not** a demonstrated no-staging success.


## General free-list walker comparison 28048: rejected before writes

A further stock GT3 disposable EE-recompiler profile (28048) was used to
test a **private offline-prototype** generalized free-list walker. It
checks reciprocal free-list and address-chain pointers and can represent
internal free blocks, but deliberately permits only a safe split before a
64-byte-aligned 32 KiB allocation. Five new **offline synthetic** tests
passed, including an internal-block split and a stale-snapshot rejection.

During the 28048 live preflight, however, the current GT3 native free
list contained **no candidate meeting those strict conditions**. The
walker rejected the request with **"no suitably aligned free native block
found"**. The VM was terminated; **zero heap writes, code writes and
hook installations occurred**. The generalized prototype remains private
and unqualified for live activation rather than being promoted to a
production allocator by relaxing structural checks.

The no-staging capability is consequently **heap-state-dependent** at this
stage, even though the successful 28043/28044 interpreter runs established
feasibility.
