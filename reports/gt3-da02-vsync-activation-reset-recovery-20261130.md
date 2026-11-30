# GT3 DA02: CPU-thread hook admission and native reset-based failure recovery

**Date:** 2026-11-30. **Test environment:** independent stock Linux PCSX2 2.9.129 scratch-profile instances, original GT3 USA v1.10, original BIOS, no mandatory Cabinet Manager. Every modified VM was owned/disposable within the bounded research harness. **This is NOT a supported unattended non-owned installer.**

## Purpose

The prior chained F9 stage uses five EE-thread VSync chunks to transfer the existing 2,736-byte GT3 PFWE STATUS-ACK resident and 11 native-heap edits. It has a fail-closed progress marker, but its second-stage 14-hook activation was an **unguarded repeating native patch**. There was also no direct live proof that a VM containing a *complete but never activated* heap allocation could recover through F8 without terminating PCSX2.

This continuation tackled both actual failure cases. Existing native PFWE callback/ACK/replay code and the managed relay were not changed.

## New research-only hook admission code

Commit **303c33848eb4b6f3ec9ae5cc2eeeed6445e13890** adds `research/gt3/pnach_vsync_activation.py` and six directly targeted regression tests.

`render_vsync_activation(prepared, watches=...)` produces **patch text only**. It never opens PINE, writes guest RAM, touches the local patch directory, starts/stops PCSX2, or authorizes publication. The exact GT3 USA 1.10 candidate must already be staged and externally fully read-verified. All patch writes are PCSX2 native EXTENDED commands gated by 16-bit D-code comparisons evaluated in the emulator's EE CPU-thread VSync callback, not an external stale readback.

The live native activation patch checked **106 halfword preconditions**: stage progress=5, zero activation marker, original native PFWE server registration and handler, 11 current allocated heap metadata words, all 14 original hook words, exact original GT3 executable anchors and native pre-link observations, and six spaced words from the relocated adapter image. All 14 hooks were written consecutively, and the activation marker at `guest_base+0xFF8` was set to 1 **last**. A later VSync sees marker=1 and refuses to repeat activation. Every conditional skip count fits stock PCSX2's 8-bit interpreter limit.

**Limit:** this checks six selected code words, not a full in-emulator cryptographic image digest. The host previously verified all 2,736 bytes. These checks still cannot make the external PINE preflight atomic, authenticate savestate/reset epochs, prove native heap/IOP quiescence or guarantee a fully reversible multiword transaction.

The exact test source/test Git blobs were compared against the committed tree:
- `research/gt3/pnach_vsync_activation.py` `feb8f193cc8ed3dbd012d7e7fcb73500083d8d1b`
- `tests/test_gt3_pnach_vsync_activation.py` `1facbca274cad8bd1466b09a0c38bd66a5428a8e`

**6/6 targeted tests pass**, including a synthetic D-code interpreter verifying that changed heap, changed native handler, incomplete stage, or changed sampled code prevents *all 14* activation writes. No unrelated full regression was repeated.

## Live case A: unfinished native staging, IPC disconnect and reset

Fresh disposable stock VM. The third of five chained native stage chunks was intentionally refused. Actual guest progress stopped at **2/5**; first code instruction=0; **969 adapter bytes missing**; all 11 native heap metadata fields and all 14 original hook words remained unchanged; original PFWE handler remained `0x0026E5C0`. The conditional patch was disabled without attempting rollback.

The initial PINE client closed while PCSX2 remained alive. A second independent PINE client verified the same incomplete progress and original PFWE handler. A normal **F8 VM reset** then erased the partial code and progress marker; **PCSX2 PID 25439 and PINE socket inode 1322468 remained unchanged**. The original GT3 pre-link tuple `(0, 9753904, 0, 0, 0)` and original handler returned. Closing the new observer left the PCSX2 process alive. The owned harness later stopped emulator, hub and Xvfb normally, exit **0/0/0**.

## Live case B: stage complete but native activation refused

Fresh disposable stock VM. The 695 code/heap words were installed using the unmodified five-chunk native F9 chain, progress **5/5**, original adapter image exact, all 11 heap edits present. The guarded activation was deliberately altered so the original PFWE handler comparison failed, while all other tests remained valid. The native patch's **121 EXTENDED commands** ran, and **zero hooks** changed; activation marker stayed zero, original PFWE handler stayed registered and the VM remained running. Disabling the patch did not implicitly restore the allocated heap.

A further fresh disposable run repeated this setup and **tested recovery instead of terminating the emulator**. A new PINE client observed stage progress (5), hook activation marker (0), still-running PCSX2, and the untouched original handler. Native **F8 reset** erased the 2,736-byte inactive resident and both progress markers. The original GT3 executable/driver returned to pre-link with original 14 hooks and original PFWE handler, **without PCSX2 relaunch**. PCSX2 PID **27066** and socket inode **1323629** remained unchanged; both independent PINE observers closed while the emulator was alive. The separately owned test harness subsequently exited its three processes **0/0/0**.

**Recovery is by explicit full guest VM reset**, not native heap rollback, resident hot-free, game-continuing recovery or undisturbed multiplayer. Do not automatically restore earlier heap snapshots.

## Live case C: guarded activation and original native STATUS effects

Another fresh disposable GT3 VM used the **unchanged opt-in 2,736-byte PFWE STATUS-ACK adapter**, the five-stage chained native F9 loader, and the new CPU-thread hook activation. PINE guest writes were explicitly blocked during the entire installation.

Code and all 11 heap edits passed exact readback; progress=5. PCSX2 evaluated **106 D-code conditions**, installed all **14 hooks**, and committed one-shot activation marker=1. Both patch files were removed/disabled after the verified phases.

The original GT3 menus entered **Arcade > i.LINK Battle**, native handler changed to `0x00AFC790`; `handoff=1`, `ready=1`, worker thread=21, heartbeat **33→111**, fresh generation **1401186040**, fault=0. Only **after installation** the test harness allowed the established PINE mailbox publication mechanism. A native STATUS callback returned matching generation-bound **ACK ID 1**, idle event state, and the **exact original game's 76-byte native STATUS memory block** matched the callback. An independently opened PINE client observed the same handler and generation, heartbeat **238**, with PCSX2 still alive. The owned VM, hub, and Xvfb subsequently exited **0/0/0**. No original game image/BIOS/PCXS2 binary was modified.

## Separate native memalign bootstrap experiment (negative/inconclusive)

An opt-in initial-boot `.pnach` trial loaded the *previously authenticated* 1 KiB historical GT3 `memalign(64,32768)` bootstrap and its single original malloc hook through stock `patch=0`, **257 writes**, with no PINE guest writes. PCSX2 recognized 257 active game patches, and GT3 displayed its memory-card warning, but the harness did **not observe** the expected allocation-return marker within 90 seconds. It therefore **does not qualify** game-owned allocator bootstrap through the boot patch loader. Its temporary 1 KiB code cave is not exclusively owned, as already documented in the earlier historical `live_native_alloc.py` proof. The owned VM required the disposable cleanup fallback (exit -9); no claim of guest-owned bootstrap completion is made.

## Decision and remaining architectural gates

**Demonstrated:** native EE-thread conditional admission can refuse all hook writes on a mismatched PFWE registration; matching conditions can activate the existing adapter and preserve PFWE/ACK. Both incomplete staging *before* native heap modification and refused activation *after* heap modification can be recovered by an operator-directed native F8 VM reset while PCSX2 itself remains running and independent PINE observers disconnect/reconnect.

**Not proven:** the supported ownership of the guest staging arena at all times, actual guest-executed native `memalign` bootstrap using a non-borrowed entry, IOP/DMA exclusivity, atomic all-or-nothing heap reservation, safe rollback/hot-free without resetting GT3, pending PFIM/PFIS/PFWE reconciliation after abrupt disconnect, savestate/VM-reset authentication beyond guest observations, or two actual native GT3 consoles.

Keep PR **#38 draft**. Do not enable unattended non-owning installation on arbitrary user PCSX2 instances from these results. A manual F8 guest reset is an explicitly destructive game-session recovery step, not seamless multiplayer rejoin.

## Reproducible evidence

Exact scripts, live stdout, stock emulator logs, locally tested generator/test file and SHA-256 manifest are in `gt3_da02_activation_reset_recovery_evidence_20261130.zip`, SHA-256 **ff19494390a1bcad2e0ab49abde7f7e19e4caa31d81853b9eb070eda89e3b9a1**. No copyrighted game ISO, PS2 BIOS or PCSX2 executable is included. Cgroup `oom=0` and `oom_kill=0` after all trials.

Notable SHA-256 logs:
- Partial stage reset `878a84e761d783c5920975744e3493b2cd3eb8efe2818caef90bd68bba8215f0`
- Guarded activation refused `04e054d2e1771da98518d2a9dfb155f531803ac8ebd3f3f6da655df9d132e272`
- Guarded activation valid PFWE/ACK `5abc366255419fa9a6051e6118876aae09d61372bb787b14e632212cae45820f`
- Full stage, activation refusal, F8 recovery `eb6037041d4532003c515478a354f4c6ac31f95b8c9f2ba96a4ec7ed6e0d05cf`
