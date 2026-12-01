# DA02: stock Linux PCSX2 EE-thread suspension, PINE availability and fail-safe tracer loss

**Date:** 2026-11-30. **Status:** research-only; does **not** qualify unattended installation or resolve bootstrap-memory ownership.

## Why this experiment was necessary

The DA02 PINE-only guest-commit demonstration used a 1,024-byte bootstrap at `0x0049ED40..0x0049F13F` and state at `0x0049F000`. The existing original GT3 US 1.10 research profile `research/gt3/gt3.u.110.protocol` identifies `receive_frames = 0x0049ED40`, and the original-code anchor at `0x0022D054 = 0x24A5ED40` corroborates that incoming-frame address. These bytes are therefore **not** an owned code cave. PINE status == running/paused and repeated readbacks cannot confer ownership. Do not use that bootstrap on a user-owned VM; a later incoming-frame exchange may overwrite bootstrap bytes.

## Environment

- Stock, unmodified **PCSX2 v2.9.129 Linux** extracted from the user-supplied `PS2-RevEng.7z.001/.002`, with original user-provided **GT3 USA v1.10** in a disposable owned process.
- GT3 PINE identity observed: `PBPX-95503 / 8aa991b0 / 1.10`.
- The original game instructions remained `0x0026C3AC = 0xFFB00000` (malloc intercept site) and `0x0022D054 = 0x24A5ED40` (incoming-frame pointer anchor).
- Writable Linux `XDG_RUNTIME_DIR=/tmp`, PINE socket `/tmp/pcsx2.sock.7651`. On this runtime, using the inherited `XDG_RUNTIME_DIR=/run/oai` initially caused stock PCSX2 PINE bind failures; changing it corrected the issue. Emulator process **PID 1057**, EE **CPU Thread TID 1060**, separate **PINE Server TID 1063**.

## Actual stock-binary experiments

1. Applied **`PTRACE_SEIZE` + `PTRACE_INTERRUPT`** to the exact EE `CPU Thread`, waited for an acknowledged ptrace stop; the PINE thread was **not** suspended.
2. Measured `/proc/1057/task/1060/schedstat`: **149,657,021 ns** CPU execution over the baseline interval; **0 ns** execution in the 400-ms stopped interval; **199,879,709 ns** CPU execution after `PTRACE_DETACH`. PINE status and original game identity/instruction readbacks remained available while EE was stopped. A new independent client reconnected after detach.
3. In a separate disposable trial under the *same* acknowledged EE stop, PINE performed a **temporary, reversible data-only** `Write32` at `0x01FFFFFC`: original `0x00000000`, transient marker `0xA5A55A5A`, then original `0x00000000` restored and verified **before CPU resume**. A post-resume PINE client again read `0x00000000`. This address is **not** a qualified guest-owned allocation. No executable, GT3 hook, or adapter bytes were written.
4. In another trial, a dedicated ptrace controller stopped TID 1060 and was deliberately killed with `SIGKILL` **without manual detach**. CPU execution remained **0 ns** during the 400-ms stop, then advanced **197,304,280 ns** after controller death. Stock PCSX2 PID 1057 remained alive; PINE reconnected and returned the same original GT3 identity and instructions. No VM or emulator relaunch was required.

These are live execution and IPC observations, not merely synthetic tests or successful RAM readback.

## What this establishes and what it does not

**Established on this disposable Linux environment:** `PTRACE_SEIZE/INTERRUPT` can produce a positively acknowledged host EE-thread stop while stock PINE remains responsive, allowing bounded read-only observation and transient reversible *data* writes. Detach and abnormal tracer termination returned CPU execution without requiring PCSX2 to exit. The PINE `MsgStatus` result remained `Running` during external EE-thread stop; **it is not evidence of host quiescence**.

**Not established:** arbitrary user-owned PID attach permission (different Linux Yama, UID, sandbox or Windows conditions); exclusion of UI-driven VM reset, savestate load or other PCSX2 threads/MTVU/GS; a global IPC/EE/JIT atomic memory transaction; coherent executable hot-patching; stable allocation ownership of the bootstrap; a safe native allocator reservation; mid-commit 14-hook rollback; safe unload/free; or two-emulator multiplayer. An OS-thread stop alone **does not** fix the occupied `0x0049ED40` receive-frame buffer. `PTRACE_DETACH` does not invalidate compiled EE code.

## Engineering decision

1. **Disqualify `0x0049ED40..0x0049F13F` as bootstrap storage**, including the overlapping `0x0049F000` state mailbox. Preserve existing positive and corruption-rejection evidence but do not reuse this cave for unattended deployment.
2. Treat a narrow, user-authorized **Linux ptrace EE-thread lease** as a possible *research* foundation only. Before installing executable bytes, establish genuine guest-owned bootstrap allocation, account for VM reset/savestate and all concurrent guest-accessing threads, and demonstrate the JIT transitions on both cold and previously compiled code.
3. If unrestricted stock PINE attachment remains a product requirement, note that current stock PINE has no suspend/lease, allocator invocation, or transactional guest-code execution command. No safe fully unattended arbitrary-VM installer has been demonstrated with stock PINE alone.
4. Do not modify the established PFWE handler, generation-bound STATUS ACK/replay rejection or managed relay. **Keep PR #38 draft** and prohibit production direct writable activation until those additional gates pass.

### Evidence files

The same-turn downloadable evidence bundle includes the exact research scripts `verify_cpu_thread_pine.py`, `disposable_pine_write_under_stop.py`, `verify_tracer_exit_recovery.py`, JSON results, and the unmodified emulator's test log. No BIOS, disc image or emulator binary is included.


## Follow-up: verified native-heap reservation / stage / complete rollback under the acknowledged EE stop

A **separate newly launched stock PCSX2 2.9.129 / original GT3 USA 1.10** owned/disposable VM (PID **1317**, CPU TID **1320**) tested a deliberately restricted alternative to the occupied receive-frame buffer. The tested research script copied the **audited `native_heap_general.py` split constraints**, rejecting invalid allocator object fields, nonreciprocal address/free links, incorrect alignment and changing snapshots.

Under `PTRACE_SEIZE` + `PTRACE_INTERRUPT` with a **confirmed stopped EE CPU thread** and live PINE IPC:

1. The original GT3 native allocator object at `0x004A9EC0` and its free-list Rep passed audited structural checks; the first eligible free block was selected.
2. An aligned 32 KiB candidate at **`0x00FCF840`** was reserved with **11 structural allocator-word edits transmitted via PINE**, with readback after the split.
3. PINE transferred a **1,024-byte distinctive inert data pattern** into that reserved block, and full readback matched.
4. The **entire 1 KiB original content** was restored and checked, followed by **all 11 original allocator words** restored and checked in reverse order, **before** `PTRACE_DETACH`. CPU scheduling time advanced **0 ns** throughout the transaction.
5. GT3 resumed in the **same emulator process**; a fresh PINE client reconnected and verified **14/14 original integration-hook instructions**, original PFWE descriptor handler **`0x0026E5C0`**, the original malloc entry **`0xFFB00000`**, the original native allocator head **`0x00FCF800`**, and original i.LINK incoming-frame anchor. All verified. The owned test VM then exited normally via SIGTERM.

**Newly established:** stock PINE can stage and fully reverse experimental native-heap metadata and 1 KiB content **without any borrowed driver-frame/code cave**, while the OS EE CPU thread is positively stopped and PINE remains responsive. This removes the fixed receive-buffer storage dependency for a **pre-execution staging/abort candidate** under tightly contained conditions.

**Still not established:** this was a **host-synthesized free-list split**, not a native `memalign` call; no staged bytes were executed, no temporary executable hook was installed, no adapter committed, no JIT transition tested, and no production installation permitted. This does not yet prove native allocation can survive resumed guest use or be safely returned after executed bootstrap code; active-adapter cleanup and reset coordination also remain unqualified. The 14 PFWE integration hooks were **not touched**, and existing guest STATUS ACK and replay code was unchanged.

**Decision:** Prioritize relocating the small bootstrap into a **verifiably reserved native block**, and qualify guest execution/JIT, failure recovery and block reclamation in controlled owned VMs before enabling anything on arbitrary user-owned VMs. Keep PR #38 draft.


## Follow-up: actual code execution from the reserved block, native memalign, and explicit guest abort

A third **owned/disposable** stock PCSX2 2.9.129 original GT3 USA 1.10 process (**PID 1527**) performed the first code-cave-free native-heap **MIPS bootstrap marker execution**. Under the same acknowledged `PTRACE_SEIZE/INTERRUPT` EE CPU-thread stop and separately responsive stock PINE server, the host planned a native 32 KiB reservation at **`0x004B2C80`** (10 structural allocator edits), transferred one 1,024-byte relocatable MIPS image to that reservation through PINE, and installed **only one temporary original malloc instruction redirect** at `0x0026C3AC`. No `.pnach` file was created; **no byte of `receive_frames = 0x0049ED40` was borrowed**. After detaching the EE CPU thread, the actual game executed the new MIPS code: **`0x51554254`** marker appeared at the block's private `+0x200` state location, and the guest code restored the original malloc instruction **`0xFFB00000`**. The emulator stayed running and the disposable process exited 0 on cleanup. This confirms the original malloc-site branch and previously unused native executable code are reached at least once on the specific stock recompiler configuration. It is **not** a proof of safe arbitrary hot/JIT invalidation or 14-hook PFWE commit.

A fourth fresh owned stock PCSX2 process (**PID 1738**) repeated the reservation and temporary original malloc redirect using a relocated bootstrap that calls GT3's actual **`memalign(64,32768)`**. The guest returned a second 64-byte-aligned native arena at **`0x00933580`**, reported phase 2, and self-restored the original malloc instruction. The initial structurally reserved bootstrap block at **`0x004B2C80`** was deliberately **not freed**. This is a distinct guest-native allocation within a one-shot test: native allocator access succeeded with a code-cave-free bootstrap, but the full PFWE payload/guest commit was not staged.

The original existing **1 KiB full PINE-only guest allocator bootstrap** was also relocated on the PR branch to use `BOOT_BASE + 0x2C0` for its command/status mailbox, rather than the unowned `0x0049F000`. Its PINE-only guest abort path was tested as a **separate instrumented research build** from that byte-matched relocated source. The controlled live trial (**PID 2400**) used this sequence:

1. The host reserved the initial 32 KiB native bootstrap block at `0x004B2C80`, staged the 1 KiB relocated full guest bootstrap through PINE under the acknowledged EE-thread stop, and changed **only one** original malloc instruction. No 14 adapter integration hooks or original i.LINK receive-frame bytes were touched.
2. The guest executed the relocated bootstrap, called GT3's real `memalign(64,32768)` and returned native allocated `0x00933580`. The allocated native Rep's two flags were `0xFFFFFFFF/0xFFFFFFFF` **before abort**.
3. PINE sent an **explicit non-7 abort command** into `BOOT_BASE + 0x2C8`. The guest took its pre-commit abort path, called GT3's native free routine, recorded allocator structures **inside guest execution before game return**, restored the temporary malloc hook itself, and resumed GT3's original caller.
4. The guest-recorded native free-list head changed from **`0x0093B580`** before free to **`0x00933550`** after free. The latter was the coalesced predecessor Rep, with address predecessor `0x00933040`, address successor `0x01F00000`, free predecessor `0`, and free successor `0x0092EE00`. The merged predecessor's free-list links satisfied the bounded structural interpretation. The original PFWE integration instructions at `0x0026E4F4`, `0x0026E50C`, and `0x00102AC8` were retained; original malloc was restored; the emulator remained running and its owned cleanup exited 0.
5. **Important negative/counterexample:** two preceding explicit-abort trials correctly reported phase 5 and restored malloc but **still showed stale `0xFFFFFFFF` allocation-header markers**. Checking those two old header words as if they must become zero after native free was an incorrect assertion: native free **coalesced into the predecessor** and did not erase the now-obsolete header at `memalign_ptr - 16`. The final proof records the authoritative free-list transition and merged Rep from guest context instead. Do not infer that any stale header alone proves allocation ownership or failure to free.

This positive instrumented trial qualifies the **code-cave-free guest-native allocator / explicit PINE pre-commit abort path on owned/disposable Linux stock PCSX2**. The original 2,736-byte PFWE/ACK adapter and 14-hook commit were deliberately **not** executed on the new bootstrap path, and the initial boot block was **not** freed. The unchanged prior full-PFWE installation remains qualified only with its older **unowned** bootstrap, not yet with the new one.

### New research-only implementation on PR #38

- `research/gt3/guest/native_reserved_bootstrap_marker.S`, `.ld`, plus `native_reserved_bootstrap_marker.py`: explicit native-reserved MIPS marker entry; two offline relocation cases.
- `research/gt3/guest/native_alloc_reserved_pineonly.S` and `native_reserved_bootstrap.py`: existing full guest allocator/commit-bootstrap source with status+command mailbox moved into its native-reserved own block; 1 KiB MIPS build remains offline-only and independent of any host write authorization.
- `research/gt3/guest/native_alloc_reserved_abort_audit.S`: byte-matched **instrumented** relocated bootstrap variant that records native free-list head before/after `free`, header flags, and merged Rep fields from guest execution. The SHA-1 Git blob `1cc8bfd30dd9449d8ae574b9d4666a741915cfb7` matched the file assembled for the successful live abort trial. This audit variant has no production integration.
- `tests/test_gt3_native_reserved_bootstrap_marker.py` and `tests/test_gt3_native_reserved_bootstrap.py`: narrow offline proof-of-build/relocation and explicit rejected old cave. Existing ACK/replay and managed relay were not modified.

### Qualification boundary updated

**Improved:** native-reserved bootstrap execution, game-native 32 KiB memalign, code-cave-free PINE-only bootstrap and explicit native-free pre-commit abort under an externally acknowledged host Linux EE-thread stop, all without terminating or relaunching PCSX2 during the trial. Zero mandatory `.pnach` files.

**Still unsafe for unattended user-owned VMs:** the initial host-written one-word malloc branch is not backed by a portable stock PCSX2 transaction/lease. Linux `ptrace` may be unavailable for unrelated user-owned processes or under security policy, and stopping the EE CPU thread does not freeze all VM reset/savestate/UI/IOP activity. The initial host-synthesized native structural split is not a GT3 memalign call and needs authoritative heap/VM epoch control. Real JIT coherency for an already-executed malloc block, reset during staging/commit, 14-hook partial rollback, active worker quiescence, initial bootstrap free, and two-emulator native GT3 multiplayer remain **unqualified**.

**Keep PR #38 draft and production direct writes disabled.** Next controlled gate: compose the now-verified reserved-bootstrap transport/allocator with the previously verified unchanged 2,736-byte PFWE adapter and guest-owned fourteen-hook commit, then inject mid-commit/reset faults without allowing rollback of live or potentially referenced guest code.


### Final 14-hook abort verification and bundled evidence

A final **fresh** owned/disposable stock PCSX2 process (**PID 2484**) repeated the instrumented code-cave-free native-reserved PINE bootstrap, native memalign and explicit abort. All observed native allocation and merged free-list addresses matched the earlier successful instrumented trial, **and this time all fourteen original SIF/PFWE integration sites were read in one inventory and matched their audited original instruction words after the abort**. Original malloc `0xFFB00000` restored, process remained running and owned emulator termination exit 0. No `.pnach`, no old `0x0049ED40` cave, no PFWE resident adapter or 14-hook activation.

Evidence bundle: `gt3_da02_boundary_evidence_20261130.zip`, **SHA-256 `4d99f50b30788f1b5f4988782b8dd5d91972551cab30e3f758d93802881c2d55`**, 44 files (exact scripts, experimental MIPS source and test vectors, JSON results, stdout, and stock PCSX2 logs; **no BIOS, disc image or emulator executable**). The `guest/native_alloc_reserved_pineonly_original.S` inside the archive is byte-exact to the research source file before temporary guest free-list instrumentation, and `guest/native_alloc_reserved_pineonly.S` matches the Git blob `1cc8bfd30dd9449d8ae574b9d4666a741915cfb7` of committed `native_alloc_reserved_abort_audit.S`.

**Current gate:** safe one-shot executable entry and pre-commit abort on an owned/disposable Linux process are now live demonstrated without the unowned i.LINK buffer; **the full PFWE image and 14-hook commit have not yet been integrated on this replacement entry path**. Further work must preserve the PFWE implementation and prove interrupted hook rollback, VM reset exclusion and safe final bootstrap/worker reclamation. No production write permission.
