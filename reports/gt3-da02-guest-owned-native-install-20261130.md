# GT3 DA02: game-owned 32 KiB adapter allocation and stock PCSX2 activation

**Date:** 2026-11-30. **Status: successful disposable stock-PCXS2 live PFWE STATUS callback in original GT3 USA v1.10 using game-native memory allocation.** This experiment is not general non-owned unattended installation, safe native hot-free, or two-physical-console multiplayer.

## Objective

Eliminate the previous research path's **11 externally synthesized GT3 heap metadata edits** by making the original game call its own native allocator, then installing the *unchanged existing 2,736-byte generation-bound PFWE STATUS-ACK adapter* in that explicitly game-owned memory. No Cabinet Manager or patched emulator.

Earlier attempted stock `patch=0` initial-boot bootstrap was overwritten during GT3 initialization and never reached native memalign. Therefore the successful test waits until the complete initialized original GT3 prelink state before using stock F9 VSync patch reload. The temporary 1 KiB code cave used by the allocator bootstrap is still a **borrowed, not uniquely owned, guest address**. That is the primary remaining risk before any production adoption.

## Direct live observations

The original, independently launched stock Linux PCSX2 2.9.129 process (software renderer, no memory cards, scratch profile) was paused through its normal hotkey. Read-only PINE verified original GT3 USA 1.10 ELF/heap/PFWE signatures, and initially zero temporary research cave at 0x0049ED40. PINE installation writes were explicitly overridden to raise during all installation phases.

1. Using stock F9 native `.pnach` and the existing authenticated old `native_alloc_probe.S`, 256 EE code words were written into the borrowable temporary cave after initialization, followed by a single guarded original malloc-hook redirection at 0x0026C3AC. Normal GT3 UI input triggered the game's existing allocation call path. The guest really executed `memalign(64, 32768)`, returned **0x00AC4140**, and its game-native Rep allocation header had both allocated flags `0xffffffff`.
2. Another guarded F9 native CPU-thread patch restored the original malloc hook instruction `0xFFB00000`. The guest-owned allocation remained valid. Strict original native primitive signatures were verified while the original VM was paused. The existing opt-in guest builder linked the **unchanged 2,736-byte PFWE/STATUS-ACK adapter** at **0x00AC4140**, with fresh generation **3611014849**, 14 original GT3 integration hooks and server redirection target **0x00AC4490**.
3. The original game's `memalign` does **not** zero initialized contents. An earlier otherwise-correct trial stopped at this read-only preflight (no hooks or code installed). In the successful trial, the host used stock PCSX2's EXTENDED **4-code repeating 32-bit fill** instruction (0x2000 words x 4 bytes) to zero **only the 32 KiB guest-owned allocation** on PCSX2's EE CPU-thread VSync patch path. Twelve original-state D-conditions checked the allocated Rep headers, restored malloc hook, original PFWE registration and allocator probe state. All 32 KiB bytes were read back as zero before the patch file was removed and disabled through F9. The game-owned allocated Rep flags and original PFWE handler remained unchanged. **No PINE installation writes.**
4. The 684 original resident code words (first instruction last) were applied through five chained guarded stock native VSync groups with per-chunk progress marker at allocated base+0xFFC. Exact readback of all 2,736 bytes and progress **5/5** passed. The stage patch was disabled. A separately guarded EE CPU-thread activation patch evaluated **88 D-code conditions**, applied all **14 audited integration hooks**, wrote one-shot activation marker last and was disabled. Original heap free-list metadata was **never externally edited**. Readbacks confirmed exact original 14-hook redirections and resident code.
5. The *real original GT3 Arcade > i.LINK Battle menu* invoked the native resident, registered PFWE handler **0x00AC4490**, handoff=1, readiness=1, worker thread **27**, heartbeat **4**, matching generation **3611014849**, fault=0. The heartbeat advanced. Only at this point was the normal **post-install research mailbox publisher** allowed to use PINE guest writes. A real resident **PFWE STATUS** callback returned **ACK ID 1**, returned generation matching 3611014849, fault=0, event_state=0. The original GT3 native 76-byte status block matched the delivered payload **exactly**.
6. The first PINE observer closed while stock PCSX2 was still running. A fresh independent PINE connection discovered the same original GT3 process, registered handler, generation and worker with heartbeat **114**. The owning **disposable test harness** then shut down its emulator, hub and Xvfb separately; exit codes **0/0/0**. No game ISO/BIOS/emulator binary was changed.

## Failure cases before success

- Earlier initial-boot patch=0 bootstrap: PCSX2 accepted it, but original game initialization overwrote the borrowed code and hook; no allocator call observed. Do not assume this boot path works.
- The first game-owned adapter test stopped when the native primitive verifier rejected a **running**, rather than paused, VM. Subsequent tests retained the pause requirement and did not weaken original-code verification.
- The second test reached native memalign and restored the hook but stopped when the **32 KiB allocated guest RAM contained existing nonzero bytes**. An ordinary memalign guarantee is not a calloc guarantee. The new successful third test initialized that exact guest-owned allocation via CPU-thread stock F9 before staging any native PFWE code.

## Architectural significance and restrictions

The previous working method synthesized **11 game-native allocator free-list/header writes** from an external snapshot, risking stale allocations and TLB corruption. The new successful flow calls the *actual GT3 allocator* and no longer needs those 11 edits. All installation code writes and 14 hook changes are managed by stock PCSX2's VSync patch mechanism, **not raw PINE RAM writes**. It retains exactly the existing verified native PFWE/ACK protocol and uses the same stock emulator/game source.

However the **temporary 1 KiB bootstrap is a borrowed research region**. Until an exclusive initial code entry point is established, it is not safe to install the bootstrap on arbitrary user-owned running VMs. The bootstrap code was not automatically restored in this trial (the single hook **was** restored); no proof of guest CPU/IOP exclusion around that region exists. Stock PCSX2's extended patch batches and external PINE preflight remain non-atomic across all EE/IOP/hardware execution, and there is no safe hot-free, crash recovery, authenticated savestate/reset generation, rollback after partial hook activation, or two independently playing GT3 instances. Explicit F8 guest reset has been verified as a **destructive game-session recovery** without PCSX2 process termination, not seamless rejoin.

**PR #38 remains draft**. Do not enable automatic production non-owned installation or claim complete DA02 until the borrowed bootstrap and safe lifecycle are qualified.

## Exact evidence

Portable test-harness archive: `gt3_da02_stock_guest_owned_native_adapter_20261130.zip`, SHA-256 `50eb96b236164ca0bfda55dbfad5418bd61cb12f6fbb57b6f8cb98da4e256cb5`. Includes source harnesses, stdout, one stock PCSX2 native log, and SHA-256 manifest, but **no BIOS, game ISO or emulator executables**.

Successful third harness SHA-256 `880608ba9c8ed14e27695cddbdf816621c98b7f366ec9102376abf82893c7263`; success log `4037b51b17895299218bada32427c8995215cec30d6ca5d1cf7dd1130d597fd2`; native PCSX2 log `c5bbb2f7f66ae6568325ff2576e43efcca7e1ffcd91353b4814975f9bb3f3df1`.
