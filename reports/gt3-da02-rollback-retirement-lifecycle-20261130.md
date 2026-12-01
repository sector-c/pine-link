# DA02: interrupted guest commit, safe bootstrap retirement and read-only lifecycle gate

**2026-11-30. Stock PCSX2 2.9.129 Linux, original GT3 USA v1.10.** Each live test used an independently launched and disposable emulator, original disc and a PINE socket; no patch file, modified emulator or original i.LINK receive-frame code cave. These are **controlled research experiments**, not authorization to modify arbitrary user VMs.

## Engineering results

| Gate | Live evidence | Disposition |
|---|---|---|
| Guest commit interrupted after **1** of 14 hooks | Guest held after one proposed word; rollback requested; all 14 originals restored; original malloc restored; emulator alive/exit 0 | **PASS, controlled command rollback** |
| Guest commit interrupted after **7** of 14 hooks | Exactly seven proposed words observed before rollback; all 14 originals restored; malloc restored; emulator alive/exit 0 | **PASS, controlled command rollback** |
| Guest commit interrupted after **13** of 14 hooks | Exactly thirteen proposed words observed before rollback; all 14 originals restored; malloc restored; emulator alive/exit 0 | **PASS, controlled command rollback** |
| Guest commit interrupted after **14** of 14 hooks but before completion | All fourteen proposed words observed before rollback; all 14 originals restored; malloc restored; emulator alive/exit 0 | **PASS, controlled command rollback** |
| Successful guest commit and bootstrap retirement | All 14 hooks proposed, original malloc restored; guest tail-transferred to independent native `memalign` resident, original GT3 `free` reclaimed bootstrap; `RTOK` and native free-list head `0x0093B580→0x004B2C70`; emulator alive/exit 0 | **PASS, guest native free-return and handoff** |
| Stock PINE savestate restore after native retirement | Original save created before install; native full commit and bootstrap retirement succeeded; stock PINE load restored 14 original hooks and eliminated previous resident while preserving same PCSX2 PID, `/proc` start time and socket inode; emulator remained alive/exit 0 | **PASS, detectable lifecycle replacement** |
| F8-based reset attempt | F8 is a screenshot shortcut for this PCSX2 profile; the native adapter did **not** disappear and no reset was observed | **INVALID RESET TEST, no reset qualification** |
| Read-only session continuity model | Seven focused unit tests locally passed: prelink→active, sticky gap fault, worker/ACK/heartbeat regression, changed hook/image/handler, process/socket replacement and old-resident loss | **PASS as an offline fail-closed observer model only** |

## Guest recovery algorithm and exact scope

The research-only `guest_commit_recovery.inc.S` adds `GT3_INJECT_HOLD_AFTER` injection points at **0/1/7/13/14** write boundaries. Under the game's `DIntr` execution section, it writes the proposed hooks and publishes progress in guest mailbox fields `b30`/`b34`. For a commanded/timeout rollback it first verifies **every** already-written hook against the audited proposed word, reverts only those words in reverse order, verifies the entire fourteen-word original table and requests the guest EE cache syscall before releasing exclusion. An unexpected word enters an unrecoverable non-returning state; no speculative free is allowed.

The live trials specifically prove the **cooperative, still-executing guest rollback**. They do **not** prove recovery after the emulator/EE CPU crashes, resets or savestates between individual writes, nor a general VM-wide exclusivity guarantee. Keeping the old PFWE adapter unchanged means prior PFWE STATUS ACK and replay tests remain separate verified results, **not** newly retested in these fault-injection VMs.

## Bootstrap retirement

The bootstrap's successful path calls `guest_bootstrap_retire` in the **different game-`memalign`-owned resident** and never returns to the freed bootstrap executable allocation. The routine calls the original GT3 `free` on the original host-reserved boot block, records before/after native free-list heads and publishes `RTOK` only after the guest-native free returns. It restores the intercepted malloc frame's registers and transfers control directly to the original GT3 continuation. The live test observed all fourteen proposed hook words, original malloc, `RTOK`, free-list metadata and normal PCSX2 survival.

This demonstrates retirement of an inactive bootstrap in a controlled native heap. It does not prove a global EE/JIT instruction-cache flush or guarantee no foreign EE/IOP code or savestate can reference that block. The resident PFWE worker itself is **not** hot-freed.

## VM lifecycle

A real stock PINE savestate test is stronger evidence than tracking only emulator PID. The saved preinstallation GT3 was restored **after** resident installation and boot retirement; the fourteen hooks reverted and prior resident ownership disappeared, although the process, process start time and socket inode all remained unchanged.

The `NativeSessionContinuity` model pins full GT3 revision, emulator process start time, PINE socket inode, unchanged executable hooks/image, native PFWE handler, generation, bootstrap retirement proof, worker readiness/thread, heartbeat and generation-bound STATUS ACK. Any observation gap, pause, changed resident or regression faults it *permanently*. It is intentionally **read-only**, with `write_authorized=False` and `reset_epoch_proven=False`. Because stock PINE does not expose a reliable monotonic reset/savestate epoch, a restore to an **indistinguishable earlier snapshot entirely between samples** is impossible for this observer to detect. Automatic reattachment and automatic replay of mailbox events remain prohibited.

## Reproduction and evidence

The full 31-entry source/log/archive bundle was generated and verified from the actual disposable stock PCSX2 tests:

- Archive `gt3_da02_rollback_retirement_epoch_20261130.zip`, SHA-256 `70a1a1c97819b7f91b14ee6a49b5f38a230433b177b27e1e9ecbdeddc32f2911`.
- Individual machine-readable results: `recovery_rollback_after{1,7,13,14}.json`, `retire_positive_after-1.json`, `savestate_after_retire_positive_after-1.json`.
- Executed Python/MIPS research harnesses and local test sources, emulator logs, hashed manifest.
- No proprietary disc, BIOS, original game executable or PCSX2 binary packaged.

**Decision:** the cooperative rollback, guest-native bootstrap retirement and detectable savestate-replacement *research gates passed*. A real unexpected reset/crash mid-commit and a trusted emulator-wide VM epoch still block production. Keep **PR #38 draft**, all automatic guest writes disabled; do not claim complete general-purpose interrupted-commit recovery, unattended bootstrap retirement or reliable lifecycle synchronization for arbitrary stock PCSX2 installations.
