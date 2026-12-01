# GT3 DA02: interrupted-commit rollback, guest-native bootstrap retirement and same-process savestate loss

**Checkpoint:** 2026-11-30 17:33 MST (America/Phoenix). **Experiment completed later the same evening.**
**Scope:** original GT3 USA v1.10 on **unmodified PCSX2 2.9.129 Linux**, independently launched **owned/disposable** research VMs. No `.pnach`, F9, Cabinet Manager, modified ISO or borrowed `0x0049ED40` incoming-frame buffer.

## Qualification results

| Gate | Live evidence | Decision |
|---|---|---|
| Cooperative interruption after **hook 1** | Guest validated partial hook snapshot, reversed exactly its written hooks, verified **14/14 originals**, restored malloc, emulator exited 0 | **PASS, controlled rollback** |
| After **hook 7** | Same, plus all original fourteen hooks verified | **PASS, controlled rollback** |
| After **hook 13** | Same | **PASS, controlled rollback** |
| After **hook 14** | All 14 had changed, guest successfully reverted **all 14**, restored original malloc and emulator continued | **PASS, controlled rollback** |
| Successful **bootstrap retirement** | Guest transferred control into separately memalign-owned resident before native `free(context,boot_base)`, wrote **RTOK** after native free returned and restored original malloc frame. All **14 proposed hooks** persisted and emulator exit 0 | **PASS, one-shot retirement** |
| Independent address relocation | Boot reservation at `0x00520040` also retired successfully, versus earlier `0x004B2C80` | **PASS, one alternate address** |
| Same-process lifecycle loss via **stock PINE save/load-state** | Original VM saved before installation. After positive commit and retirement, stock PINE LoadState restored original 14 hook words. **PID, /proc starttime and Unix socket inode stayed identical.** Emulator survived and exited 0 | **PASS, observed state loss detected** |
| Read-only monotonic/process/code guard | 7 local focused tests, strict sticky rejection on hook/image loss, PID/starttime/socket changes, worker/ACK/heartbeat regression and monitoring gaps | **PASS, offline fail-closed model only** |

### Important limit: cooperative rollback is not arbitrary crash recovery

The test variant inserts a bounded **guest-owned** hold after N writes while retaining the original guest **DIntr** section, then accepts a **data-only** command (rollback or continue) or times out to rollback. The guest first verifies all modified words are exactly its audited proposed instructions, restores them **backwards**, rechecks the full original fourteen-word inventory, requests the native EE FlushCache syscall, and releases interrupt exclusion. A mismatched intermediate hook causes an unrecoverable fail-closed loop that **does not free any potentially executable resident memory**. The tests do not interrupt host/emulator execution abruptly mid-instruction and do not establish cross-VM/reset/crash rollback. No PINE hook-site writes were used.

Each trial independently started a stock PCSX2 process. Successful rollback left the native PFWE prefix unchanged, native `memalign(64,32768)` at `0x00933580` and malloc instruction `0xFFB00000` restored; each emulator remained alive before controlled cleanup and exited normally. Partial image lengths were **3,776 bytes**. Existing production PFWE/ACK/replay logic remains untouched.

### Successful bootstrap retirement (new guest code)

A separate native-reserved guest bootstrap changes only on the **success** path: after full fourteen-hook commit and malloc-word restoration it **tail-jumps into a resident-side epilogue** in the other native-allocated 32 KiB arena, avoiding return to code in the boot allocation after the native `free` call. The resident writes `RTIN`, calls GT3's original native free routine on the boot allocation, captures post-free list links, writes `RTOK`, restores the original game frame and jumps back to the original malloc continuation.

Actual controlled run recorded:
- Bootstrap resident `0x004B2C80`, native adapter `0x00933580`; 1 KiB PINE bootstrap and **3,952-byte** guest adapter/rollback/retirement image. The first **2,736 bytes** are the unchanged PFWE prefix with checksum **`0x49E38F28`** for this arena/generation.
- No EE CPU scheduling during initial positively acknowledged ptrace staging; 10 native Rep edits. The guest committed **14/14 hooks**, restored original malloc and emitted **RTOK**.
- Native free-list head `0x0093B580 → 0x004B2C70`, captured merged Rep fields `0x004B2C40,0x004BACB0,0,0x0093B580`. Process stayed alive; owned cleanup exit 0.
- Another fresh trial with preinstallation PINE SaveState had **11** audited native Rep edits and bootstrap at `0x00520040`. The resident emitted RTOK again; free head `0x0093B580 → 0x00520000`. This proves the implementation must not assume a fixed bootstrap address or that the boot address is always lower than the native adapter address.

These are **guest-native one-shot freeing observations**. This does not prove arbitrary JIT cache coherence, active worker teardown/free, reset in the free routine, or production-safe release of an arbitrary user-owned VM.

### Same-process, same-PINE socket: why PID continuity is insufficient

The final test used **PCSX2's native stock PINE SaveState (command 0x09) and LoadState (0x0A)**. An original preinstall snapshot was saved in a disposable scratch profile before the bootstrap was staged. After successful adapter commit, bootstrap free and RTOK, PINE LoadState restored original GT3 code, thereby erasing the guest resident in the *same emulator PID*. The same process start time and PINE Unix-socket inode persisted. All fourteen integration hooks returned to their original instructions and the emulator continued. The saved-state file from this successful test was removed afterward.

This is a concrete positive test of **same-PID guest lifecycle discontinuity**. Code/hook validation and generation-/heartbeat-based sticky guards are essential; even they cannot detect a VM that loads a savestate containing the *same exact* adapter generation, thread and state between observations. **Stock PINE does not expose a trusted CPU-thread save/load/reset epoch.** Neither this report nor the new read-only model asserts a fully reliable reset lease for arbitrary user-owned processes.

A separate earlier attempt used F8 and initially failed to reset. Inspection of this exact PCSX2 research profile showed **F8 = Screenshot**, not reset. These tests were therefore not counted as lifecycle evidence; the native supported PINE save/load commands were used instead.

## New research-only PR source

- `research/gt3/guest/guest_commit_recovery.inc.S`: isolated guest-controlled interrupted 14-hook rollback variant. The original `guest_commit.inc.S` and verified PFWE guest files remain unchanged.
- `research/gt3/guest/guest_boot_retire.inc.S`: native-resident-only bootstrap-free and original-frame continuation.
- `research/gt3/guest/native_alloc_retire_on_success.S`: positive-only bootstrap to resident tail-call.
- `research/gt3/native_retirement_candidate.py`: offline builder for exact PFWE-prefix preserving adapter, bounded experimental hold and relocated boot trampoline. It does not write guest memory or activate an emulator.
- `research/gt3/native_session_lifecycle.py` and `tests/test_gt3_native_session_lifecycle.py`: **read-only**, sticky fail-closed continuity model; **no write authority** or authenticated VM epoch.
- `tests/test_gt3_native_retirement_candidate.py`: offline build/relocation checks; **no fresh full-suite or remote GitHub Actions run claimed for these new branch source files**.

Local evidence was generated with exact assembled research copies, then the corresponding research-only sources were added to the PR. The attached reproducibility archive retains the tested source, harness, JSON results and emulator logs for comparison against the branch. It contains no game ISO, BIOS, emulator or original game executable.

## Evidence archive and deployment decision

Archive `gt3_da02_rollback_retirement_epoch_20261130.zip`: SHA-256 **`c7bd0f19a1a131b8942143861990639d473504af9c9fc1dceb260097eb6b700d`**, **31 entries** including SHA-256 per file and no proprietary game/media binary.

**Keep PR #38 draft.** Production auto-writes remain off. The controlled guest-active rollback, native boot-block retirement and observed same-process savestate-loss checks are now demonstrated. **Still unqualified:** interruption by a genuine VM reset/crash between hook writes, PCSX2-wide exclusive execution/JIT and IOP quiescence, safe active PFWE worker stop+reclamation, a trusted emulator VM lifecycle epoch and two-real-emulator GT3 multiplayer. A fully reliable unattended user-owned attachment will require emulator-native lifecycle/safepoint support or equally authoritative ownership of the entire VM lifetime.
