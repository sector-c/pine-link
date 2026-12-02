# GT3 USA v1.10: CORE global heap contract and live initialization (2026-12-01)

## Result
**Twice reproduced in stock PCSX2 2.9.129, read-only PINE.** GT3 CORE sets up its own global allocator after its original bootloader has loaded CORE and during the observed kernel/bootloader memory transition.

The original decoded CORE code and initialized data (not just a decomp source guess) establish:
- `_end` = `0x004B2C0C`; aligned arena base = `0x004B2C10`
- arena limit = `0x01F00000`, exclusive; arena size = `0x01A4D3F0` (27,579,376 bytes, about 26.3 MiB)
- global allocator object at `0x004A9EC0` (inside CORE BSS)
- static heap state words: `heap_base=0x003531C8`, `heap_size=0x003531CC`, `heap_start=0x003531D0`, `heap_limit=0x003531D4`
- `heap_init_once=0x0026C228`: on first call, `memset(base,0,size)` at JAL `0x0026C270`, then `Allocator::assign` at JAL `0x0026C284`. Subsequent calls skip the clear.
- `malloc=0x0026C3A8`; `memalign=0x0026C428`; `free=0x0026C380`.
- Arcade i.LINK dispatch remains original: JAL at `0x001152CC`.

Source interpretation from `Silentwarior112/gt3-decomp/core/src/engine/pdistd/T532_heap.cpp`, `core/src/game/menu/framework/T204_menu_heap.cpp`, `core/ref/CONTEXT.md`. Original core bytes verified by `research/gt3/core_heap_audit.py`.

## Repeated runtime observations

Tested against the original GT3 bootloader and decoded CORE on an isolated Linux/Xvfb PCSX2 profile with PINE enabled. The temporary ISO is **incomplete**; this is an **early-boot** verification and not a full-game or i.LINK lobby test. All PINE operations were Read32; no injected instructions were run.

| Run | Sample | Boot entry | CORE entry | heap_base | heap_size | Allocator object first word |
|---|---|---|---|---|---|---|
| A | 4.210s | original | original | 0 | 0 | 0 |
| A | 7.519s | zero | original | `0x004B2C10` | `0x01A4D3F0` | `0x004B2C10` |
| B | 4.211s | original | original | 0 | 0 | 0 |
| B | 7.517s | zero | original | `0x004B2C10` | `0x01A4D3F0` | `0x004B2C10` |

In both runs, the initialized `heap_start` and `heap_limit` match the static program data (`0x004B2C0C` / `0x01F00000`). The unchanged i.LINK JAL verifies the expected CORE text was loaded.

**Implications:** the initially free global heap is explicitly zeroed on GT3's first malloc-family call. Hand-placing code in that range before initialization would be erased. Using a **live, owned allocation from GT3's global allocator after initialization** is a substantially better design than guessed unused EE RAM.

**Important distinction:** menu objects use an independent stack of four temporary `pdistd::Allocator` instances, pushed/popped in `T204_menu_heap.cpp`. Do not use the current menu allocator for code that must survive leaving Arcade mode.

## Remaining validation before installing an executable worker
1. Determine a safe, game-controlled one-shot allocation call site after global heap init but before first link-dependent operation; preserve ABI and original arguments.
2. Prove an allocation through GT3 global allocator stays owned over menu backtracking, repeat entry, and race/exit transitions. A byte snapshot is **not** allocation ownership.
3. Validate EE instruction cache/recompiler execution of the allocated code and avoid unsafe PINE writes on a concurrently executing EE.
4. Repeat with complete original media and two running emulators; the incomplete ISO cannot establish a successful i.LINK race.

No production hooks or relay modifications in this research.

## Critical reinterpretation of the earlier bootloader wipe

The old bootloader addresses `0x01000008` and `0x01016F70` lie **inside** GT3's first-use global heap clear range `[0x004B2C10, 0x01F00000)`. Therefore the *game's own* `heap_init_once` -> `memset` is an independently verified concrete mechanism that would wipe those addresses after CORE starts, **without** needing to attribute that observed wipe to the BIOS's `InitializeUserMemory` call.

Evidence is particularly specific in both independent live samples:
- At ~4.21s the bootloader bytes are original and the global `heap_base`/`heap_size` are both zero.
- At ~7.52s the bootloader bytes are zero and `heap_base`/`heap_size` hold the exact computed arena bounds; the allocator object points at the arena base.
- Static original CORE code explicitly invokes `memset(base, 0, size)` prior to writing those heap state words.

This **strongly supports GT3's own heap initialization** as the cause of at least the late clearing of the bootloader region. It does not rule out other clears or prove exact instruction timing without an execution trace. The previous kernel report established an existing live kernel `InitializeUserMemory` routine but not its invocation at the time of this event. Do not treat the kernel routine as uniquely causal.

The key implementation safeguard is that calling a first allocation already invokes `heap_init_once`, so any guest-owned persistent code must be installed *after* this clear, and its address must be retained by an actual allocator allocation (not guessed).

## Additional read-only live allocator metadata

In a third isolated early-boot PCSX2 run, PINE inspected the six-word `pdistd::Allocator` instance at `0x004A9EC0` and the first 16-byte allocation header at `0x004B2C10`:
- At ~7.83s: global allocator vptr was `0x00346098` (expected), while `first`/`end`/`head`/`freeList` remained 0.
- At ~8.43s: `first=0x004B2C10`, `end=0x01F00000`, `head=0x004B2C10`, `freeList=0x004B2C60`, `vptr=0x00346098`, `fit_mode=0`.
- First allocation header `0x004B2C10`: `prev=0`, `next=0x004B2C40`, `prevFree=nextFree=0xFFFFFFFF`, matching the source-defined **allocated** block marker; its payload begins at `0x004B2C20`.
- In subsequent samples (8.73s, 9.04s), the free-list head advanced to `0x004CD480` and `0x004DDA40`, consistent with further allocations.

This verifies allocator header semantics against **live memory**, not merely inferred code. It does **not** identify an allocation suitable for repurposing: the existing blocks belong to the game. New persistent storage must be allocated explicitly and its ownership tested. Source: `core/src/engine/pdistd/T530_allocator.cpp` in the GT3 decomp project.

## Arcade-specific ownership boundary (original code verified)

The Arcade menu itself allocates a **temporary 3.5 MiB subheap** from the *global* heap:
- `run_arcade_menu` at `0x00116508`
- `0x00116520`: `a0 = 0x40` (alignment)
- `0x00116524`: original `jal memalign` (`0x0026C428`) with delay-slot `lui a1,0x38` (size `0x00380000`)
- `0x00116534`: original `jal menu_heap_push` (`0x001B3938`)
- `0x0011658C`: original `jal menu_heap_pop` (`0x001B3998`)
- `0x00116594`: original `jal free` (`0x0026C380`) of that backing 3.5 MiB global allocation.

All of these call sites and the `0x00380000` immediate were independently checked in the user's unmodified decoded CORE image / objdump. This confirms that the backing block for an Arcade session is **deliberately freed** when the menu exits. Allocations made from its temporary menu allocator (four-slot allocator stack at `0x0049C7E0`) cannot be used for a worker that must survive exiting and reentering the Arcade menu.

The globally allocated backing block is itself *not* a suitable adapter address because `run_arcade_menu` frees it. A **separately allocated global block with retained ownership** remains the intended candidate; whether that block survives the race lifecycle still requires testing.

## Full-disc validation (previous partial-image limitation removed)

The seven original split 7z volumes were concatenated and extracted with libarchive. The resulting ISO is exactly **3,878,649,856 bytes**, matching both the archive's embedded file size and ISO9660 PVD volume count (**1,893,872 sectors × 2,048 bytes**). No disc files were modified. PCSX2 identified `PBPX-95503`, game CRC `8AA991B0`, boot ELF entry `0x01000008`.

With this **complete original ISO**, a fourth read-only PINE run reproduced:
- 4.522s: original boot and CORE code both present; `heap_base=0`, `heap_size=0`; `heap_start=0x004B2C0C`, `heap_limit=0x01F00000`.
- 7.829s: original boot entry cleared to zero, original CORE entry and arcade i.LINK JAL still present; `heap_base=0x004B2C10`, `heap_size=0x01A4D3F0`, allocator first word `0x004B2C10`.
- Captured through 32 seconds of emulation; original startup signatures remained consistent. This probe did **not** navigate the menus.

Thus the early-boot heap-lifecycle conclusion is independently reproduced on complete original media, not dependent on the earlier truncated ISO. This establishes no claim about subsequent race transitions, allocation lifetime in the Arcade i.LINK lobby, or instruction-cache validity.
