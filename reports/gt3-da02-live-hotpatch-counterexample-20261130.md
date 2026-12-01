# DA02: stock PCSX2 hot patch admission counterexample and boot-patch boundary

**Date:** 2026-11-30
**Scope:** native GT3 USA v1.10, stock PCSX2 2.9.129 Linux, independently launched **disposable** test VMs. No production installer enabled and no managed relay changes.

## Live counterexample: verified writes without guest progress

A follow-up to the independently verified two-phase full adapter installation deliberately repeated the same native stock `.pnach` F9 staging on a fresh GT3 scratch VM. The retained harness disabled all PINE *guest installation writes* and used only PCSX2's patch mechanism for the 2,736-byte guest image, 11 native heap metadata edits and 14 code hooks.

The stage applied **695 words**, and direct PINE readback verified their complete contents. Its patch file was removed and F9 reloaded to disable further application. A separate F9 patch then applied **all 14 integration hooks**, which also passed exact readback. After disabling the second patch file, the original native PFWE handler remained registered, GT3 failed to progress into i.LINK Battle, and the adapter worker heartbeat remained **0**.

PCSX2's native emulator log recorded **50 EE TLB misses beginning at 18.339 seconds**, immediately after the F9 load of the first 695-word stage. Repeated misses included instruction PCs `0x001B9FD4`, `0x00269A68` and `0x0027EBD4`, with invalid load addresses. The on-screen game remained at its opening frame; the trial was stopped and the three disposable harness processes exited 0/0/0. This is a **counterexample to treating successful 695+14 readback as an installation safety proof**. Correlation between heap metadata writes and TLB misses is strong in time but does not identify a proven root cause, and the test did not demonstrate a successful safe rollback.

The preceding independent two-generation test **did pass** on another disposable stock VM: after F8 reset, same PID/socket, a fresh heap address and generation were chosen, the adapter ran again, a native PFWE STATUS ACK succeeded and an old-generation callback was rejected with fault=4. Thus a successful controlled run and a later unstable run coexist; the design cannot yet be advertised as reliable non-owned hot attachment.

## Stock source audit: why the patch phase is not transactional

Exact PCSX2 2.9.129 source:
- `pcsx2/Patch.cpp`: `patch=1` is `PPT_CONTINUOUSLY`; `Patch::ApplyVsyncPatches` reapplies it at EE CPU-thread VSync until removed/disabled. It does not compare-and-swap the complete heap structure and hooks as one transaction.
- `pcsx2/VMManager.cpp`: `VSyncOnCPUThread` calls `Patch::ApplyVsyncPatches`, so a series of writes is CPU-thread serialized during each callback. This does **not** guarantee quiescence of the native game's allocator or IOP threads across the external preflight/patch-reload window.
- `pcsx2/Patch.cpp`: `patch=0` is `PPT_ONCE_ON_LOAD` applied through `ApplyBootPatches` at ELF startup, and `patch=3` applies on boot or when a patch is newly enabled in the GUI. `Patch::ReloadPatches` calls `UpdateActivePatches(..., false)`, so an F9 file reload alone is not documented as a `patch=3` one-shot enable operation.
- `pcsx2/VMManager.cpp`: `EntryPointCompilingOnCPUThread` invokes `ApplyBootPatches` followed by `mmap_ResetBlockTracking()` and `ClearCPUExecutionCaches()`. This provides a concrete emulator-managed *boot* boundary for a future minimal guest loader but does not reserve a GT3 heap arena by itself.

## Bounded boot-only marker probe

A separate stock instance had a harmless `patch=0` data marker at EE `0x01F00000`, already present before game startup. PINE read the specified `0x13579BDF` marker after GT3's ELF started; the emulator log confirmed one game patch loaded. An attempted later F9/F8 sequence was **not accepted as a lifecycle result**: the UI hotkey was never recorded in the emulator log, so no reset/reload conclusion is drawn from that harness. It made no executable guest edits. The boot application itself was observed.

## Decision and remaining work

**Verified in controlled live work:** Native PFWE STATUS delivery, generation-bound ACK and replay rejection; one complete two-phase stock `.pnach` installation; one successful F8 fresh-generation reinstallation in the same PID/socket; and a **separate unstable full-install run despite exact staging/hook readback**.

**Not qualified:** independent safe hot installation on an arbitrary non-owned VM, guest heap quiescence, all-or-nothing activation, automatic rollback/hot-free, recoverable in-flight PFIM/PFIS/PFWE traffic, authenticated savestate/VM-reset epoch, or real two-emulator native multiplayer.

Prioritize a **guest-owned allocator/reservation and single-use activation contract** entered at a stock emulator-managed boot or explicit quiescent boundary. The installed native PFWE/ACK implementation should be reused unchanged. Do not enable the multi-frame `patch=1` two-phase guest-write sequence automatically on user-owned running PCSX2 instances.

Evidence ZIP: `gt3_da02_stock_lifecycle_followup_20261130.zip` SHA-256 `4b8cef12a300ea216706edb0d9d20c50f97f1bdfb86598e588b51afb1b09a3ce` (harnesses, stdout, native emulator logs; no game/BIOS binaries). Exact counterexample script SHA-256 `0b57bfdfece9d7f69b3a7f4e93be9d20f1229f19791af4b890c1e4fe23b7d8b0`, stdout `7a1bdb799759e7e624aed6a099181d4811e63a5179adffa1f13a608c473e8237`, emulator log `38e84ed52032745c4c0fe8cade7af60475a92e9f593c26b85bfaa38e1ae26493`.

Keep PR #38 **draft**. No automatic independent writable activation or two-VM multiplayer qualification is claimed.
