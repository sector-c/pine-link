# GT3 DA03: production-safe native installation contract

**State: safety contract implemented; native installation on stock PCSX2 NOT qualified.** This is intentionally inert infrastructure. No GT3 auto-installation flag, automatic executable-memory writing, production callback publication or default protocol activation is enabled by this change.

## Why stock PINE cannot yet install safely

The stock PCSX2 [PINE implementation](https://github.com/PCSX2/pcsx2/blob/master/pcsx2/PINE.cpp) exposes primitive memory reads/writes and VM status, but no exclusive EE/IOP/reset execution lease, authenticated reset/savestate epoch or coherent conditional executable transaction. The PINE server runs its own host thread. Its MsgWrite32 issues a direct vtlb_ramWrite; save/load operations use Host::RunOnCPUThread. A GUI-pause indication or two matching readbacks cannot make a later host memory write atomic with original GT3 execution, IOP activity or JIT code cache.

The prior disposable race used debugger-stopped EE-thread containment. It demonstrated the GT3 native 14-hook adapter and genuine two-emulator PFIM/PFIS/PFWE traffic, but **did not prove that arbitrary independently running user emulators are safely hotpatchable**.

## New code

- adapters/gt3/install_safety.py contains an intentionally **no-write** InstallationCoordinator and a versioned AtomicEmulatorInstaller interface for a future *trusted emulator-side* implementation.
- VmIdentity requires original GT3 USA v1.10 identity, PID, process start tick, Unix socket inode, PINE connection epoch and a genuine **emulator-provided VM boot/reset/savestate epoch**. The latter cannot be fabricated from ordinary PINE observations.
- InstallIntent rejects incorrect original 14-hook sites/order, changed original instructions, malformed payloads, bad SHA-256, incorrect 3,952-byte image size, invalid native 32 KiB allocation and an overlapping bootstrap location. **A caller-supplied digest alone is not a trusted source signature:** the eventual emulator service must independently validate the reviewed source/build and relocation.
- The backend must attest and enforce exclusive EE execution, controlled IOP boundary, recompiler/I-cache coherence, authenticated VM epoch, guest-owned allocation, guest-owned atomic commit, original-hook compare and terminal quarantine on uncertain results.
- The host burns the PID/start-tick and guest generation before a transaction. Timeout, exception or incomplete/mismatched receipt becomes **outcome unknown**. The coordinator never falls back to ordinary PINE writes, never retries the same process and never kills a user-owned emulator. These in-process tombstones are defense in depth: the real emulator provider must independently maintain replay/epoch safety.
- Stock PINE is **not** an AtomicEmulatorInstaller, so attempts are rejected **before any PINE read or write**. Python subclassing and capability booleans are an interface definition, **not independent security proof**.

## Required emulator-side operation (still missing)

An implementation must enforce a single authoritative native transaction which:

1. Validates the selected original game and local process/socket/VM epoch *inside* the emulator and holds reset/load-state, guest EE, relevant IOP scheduling and JIT state consistently.
2. Proves the exact guest-native memory ownership of the relocated resident and separate bootstrap arena, rather than accepting an unowned staging buffer supplied by the host.
3. Compares all 14 original hook words before committing, validates the approved relocated executable, and synchronizes EE JIT/instruction caches.
4. Runs guest-owned interrupt-excluded commit and bootstrap retirement, verifies the installed resident/registered handler and guest worker under the same epoch, and returns one final generation-bound receipt.
5. Safely aborts and proves restoration before guest execution proceeds **or** irreversibly quarantines an unknown result. Any epoch change, disconnect, failed rollback, or callback acknowledgement ambiguity must invalidate publication and require separately verified recovery or a fresh emulator process.

A one-byte pause command, ordinary PINE conditional writes, or a host-only lock **does not** meet this contract. An opt-in PCSX2 execution service would need upstream code review and reset/IOP/JIT tests. The preferred alternative for entirely unmodified PCSX2 is discovering a legitimate **data-only original GT3 guest entry point** that performs allocation and commit from inside the game without any host instruction patch. None has been qualified. A pre-boot PCSX2 patch-engine fallback is a different tradeoff and is neither implemented nor enabled.

## Validation

Run: python -m unittest tests.test_gt3_install_safety -v

The 13 focused tests exercise stock-like PINE refusal even when paused, exact authorization, eight required capability failures, original hook/image/arena checks, one attempt per process/generation across reconnect or VM epoch drift, mismatched receipt rejection, and terminal quarantine after timeout.

A separate local research tree with an equivalent no-write safety-gate implementation completed **1,124 discovered tests, 17 skipped, zero failures**. This is **not** a fresh CI run of the GitHub branch or proof of emulator-side implementation. The prior 5m31.61s bilateral PFIS run remains a transport-endurance test, not a finished two-lap race.

## Promotion gate

Keep GT3 production installation disabled until an emulator-side or genuine data-only guest execution mechanism is qualified. Required tests cover interpreter/recompiler, reset/savestate during every stage, all 14 interrupted hook positions, host timeout/disconnect, guest memory ownership, persistent VM epoch/replay controls, and dual game traffic with process continuity. Do not merge draft PR #38's experimental writable bootstrap wholesale over current main.
