# Stock GT3 USA 1.10: real i.LINK SIF call-site reachability (2026-11-27)

**Research scope:** disposable PCSX2 Linux 2.9.129, unmodified original USA v1.10 GT3 ISO, local Unix-domain PINE, BIOS and original media kept private. The **EE interpreter** was enabled; compatibility patches disabled. **This is original-SIF pass-through instrumentation, not a working network relay.**

## First direct game-path result

The original `malloc` bootstrap (see prior native allocation reports) was installed briefly during early boot. The game called its own `memalign(64,32768)`, returning a 32 KiB, 64-byte-aligned, native-owned block at **`0x0092B540`** (Rep header at `0x0092B530`, preceding Rep `0x0092B510`, next Rep `0x00933540`, native allocation flags both `0xffffffff`).

The host copied a relocated compilation of the actual `native_adapter.S` and eleven **pass-through** landings into the beginning of this owned block (code SHA-256 `f640fa29276106820cda7706f3aa13b0c317126bf08a4938b5ed99ef8bf76c67`). The mailbox and each of eleven 32-bit counters were inside the allocated arena; no hardcoded historical 0x004C/0x004D guest layout was used.

**Before normal i.LINK navigation**, the disposable one-shot bootstrap hook at `0x0026C3AC` was restored to its original `0xffb00000` instruction and the original **1,024 temporary buffer bytes** at `0x0049ED40` were restored and verified. The bootstrap region's use was temporary and **not exclusively owned**, an unresolved production limitation. It was **not resident** during the real i.LINK test.

With the VM **Paused** (PINE status 1), the host required all eleven original SIF JAL words to match the strict USA 1.10 patch plan and installed one JAL to each corresponding native-owned pass-through landing. PINE readback verified **11/11** hook words. Each landing used scratch registers only, incremented its own native-owned counter, and **tail-jumped to the exact original SIF implementation**, retaining the original client arguments and return address. The host then resumed the EE interpreter. Unlike the modified-core proof, the 11 calls were patched live on the **stock ISO** without altering media, and their RPC behavior was not redirected.

Before the i.LINK menu, all eleven counters read zero. The game was navigated with its normal configured controller keys through **Arcade Mode → i.LINK Battle**. The following **native original-game** counter changes were observed within two seconds of selection:

| GT3 original JAL address | Original function | Calls observed |
|---|---|---:|
| `0x0026E8F0` | sceSifCallRpc | 1 |
| `0x0026EA00` | sceSifCallRpc | 0 |
| `0x0026EA68` | sceSifCallRpc | 0 |
| `0x0026EAC4` | sceSifCallRpc | 0 |
| `0x0026EB04` | sceSifCallRpc | 0 |
| `0x0026EBF0` | sceSifCallRpc | 1 |
| `0x0026EC90` | sceSifCallRpc | 0 |
| `0x0026E8AC` | sceSifCheckStatRpc | 1 |
| `0x0026E97C` | sceSifCheckStatRpc | 0 |
| `0x0026EBB4` | sceSifCheckStatRpc | 1 |
| `0x0026EC60` | sceSifCheckStatRpc | 0 |

At the time of observation, the original link countdown field `0x00350FC8` remained at `0x21c` (540), session state `0x00352CB4` remained zero, and i.LINK connection did not complete. The same four counters were stable in subsequent samples. These counters **are not PFIM/PFIS completions or linked gameplay**; in particular, original client binding may stall without working IOP servers.

## Restoration and containment

The host paused the game again and wrote back **all 11 exact original SIF instruction words**, readback-confirmed 11/11 matches, and confirmed the original bootstrap instruction. It resumed the VM and confirmed the original GT3 identity, status Running, and all eleven original instructions still present.

**The native 32 KiB block was deliberately NOT freed in the running VM.** An executing or previously JIT-compiled landing could still jump into the block, and an i.LINK setup attempt was in progress. The local EE interpreter was stopped by terminating the disposable PCSX2 process after restoring the instructions. The OS reclaimed the VM's allocation. This trial therefore establishes **live original-game hook reachability and code restoration**, but **not same-session hot free**.

## Reproducibility and safety boundaries

Source: `research/gt3/guest/rpc_passthrough.inc.S` (append after the actual `native_adapter.S`), offline preflight `research/gt3/sif_passthrough.py`, and tests `tests/test_gt3_sif_passthrough.py`. CI separately builds both relocated addresses, verifies deterministic bytes and **the exact machine-code path to original SIF**. It does not boot or alter a game.

This is a real step beyond synthetic RPC entry-point tests, but major open gates remain:

- Prove a **truly exclusively owned bootstrap** before installing any game hook.
- Safely redirect PFIM/PFIS to the actual adapter and deliver PFWE callbacks while keeping the original EE/IOP registration and semaphore behavior coherent.
- Verify EE recompiler invalidation/synchronization for **already-compiled** call sites, not just a freshly compiled interpreter hook.
- Stop new calls, drain callbacks, return all game call sites, verify instruction caches, delete worker, then **free the allocation during the same running session**, even on menu exit or disconnect.
- Bring up two simultaneously running original-game i.LINK consoles and complete menu synchronization/races.

Original GT3 ISO, BIOS, screenshots, private experiment scripts and compiled binaries were not committed. This research does not change the production protocol registry.

## Independent EE recompiler verification (second stock GT3 VM)

A separate disposable stock GT3 USA v1.10 instance used **EnableEE=true**
(normal EE recompiler), compatibility patches disabled and local PINE
slot **28033**. It was independent of the interpreter session above. The
game's native allocator returned **0x0092B540**, with a valid 32 KiB
allocated Rep header. The relocatable original-SIF pass-through adapter
was loaded into this native-owned block. The temporary original malloc
instruction and all temporary 1 KiB staging bytes were restored and
verified **before** Arcade Mode and i.LINK Battle navigation.

Under Paused VM status, all eleven original RPC JAL instructions were
verified, then eleven scoped pass-through JALs installed/read-verified.
After resuming, the counters were initially zero. Navigating original
GT3 into i.LINK Battle produced the **same four real original-game calls**
as the interpreter trial:

| Original GT3 call site | Native function | Interpreter calls | Recompiler calls |
|---|---|---:|---:|
| 0x0026E8F0 | sceSifCallRpc | 1 | 1 |
| 0x0026EBF0 | sceSifCallRpc | 1 | 1 |
| 0x0026E8AC | sceSifCheckStatRpc | 1 | 1 |
| 0x0026EBB4 | sceSifCheckStatRpc | 1 | 1 |

All seven other audited call sites remained at zero over the sampled
five-second observation. In the recompiler trial, native SIF client
pointers were **0x000C27AC** at cdCtrl.serve (0x004AB1CC) and
**0x000C2808** at cdData.serve (0x004AB1F4). Both original PFIM and
PFIS clients therefore appeared **bound**. Binding is not proof of
actual frame exchange, correct IOP functionality or a linked session.

The VM was paused again, **all 11/11 original instructions were restored**
and read-verified. After resuming, PINE reported the original identity and
Running status, and all original JALs still matched on second readback.
**No same-session free** was attempted: the native-owned observer remained
allocated until the disposable VM was terminated. A correct RAM readback
does **not** prove JIT code-cache invalidation for previously compiled
instructions.

## New paused transaction preflight and limitations

The research-only module research/gt3/paused_sif_transaction.py now
codifies the exact eleven-site preflight: it checks VM identity/paused
status, the native 32 KiB allocated Rep header, exact loaded adapter
machine code, zero counters and all eleven original call words. After a
partial PINE write it latches FAULTED, attempts best-effort restoration
*only while still paused*, forbids retry, and does not resume the game
automatically. Normal teardown requires 11/11 installed words under
pause and verifies the original words after restoration. It never
authorizes hot free, claims EE cache coherency, installs a real relay,
or substitutes for a native-owned bootstrap.

Offline simulated negative tests cover wrong revision, running VM,
wrong original words, stale counters, incorrect loaded code, invalid
native header, partial write, duplicate installation, and mismatched
restoration. The live two-VM trials used the private experiment harness
rather than this new standardized wrapper; its new tests are offline.


## Third disposable recompiler probe: observed activity after restoration

A third separate original ISO/PCSX2 EE-recompiler instance, PINE slot
**28034**, repeated the same native 32 KiB ownership, 11-site installation
and real Arcade → i.LINK Battle entry. The four previously observed sites
each incremented once; while the game remained on the i.LINK path, an
additional controller input preceded a second increment at each site.
The eleven counters before restoration were:

    [2, 0, 0, 0, 0, 2, 0, 2, 0, 2, 0]

While VM status was Paused, the host restored **all 11/11 exact original
SIF JAL words**, verified the original startup instruction, resumed, then
verified both Running game identity and the eleven original RAM words.
Three additional Circle/back inputs over roughly six seconds did **not**
change the native-owned counter array. The game still reported Running,
the original instructions remained in RAM, and the disposable VM was
terminated without attempting same-session native free.

**This is a negative counter observation, not an execution-cache proof.**
We did not independently confirm that the game traversed those four SIF
call sites *again* after restoration. The original i.LINK menu had not
completed binding/connection and the game UI was not visibly navigating
to a connected session. Therefore the unchanged counters cannot establish
that the PCSX2 recompiler had invalidated previously compiled hooks.
A later controlled game-call path or explicitly supported guest
instruction-cache invalidation is required before freeing the adapter in
a running recompiler VM.
