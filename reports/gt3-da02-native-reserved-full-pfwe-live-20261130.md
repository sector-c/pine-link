# DA02: native-reserved PINE bootstrap + full PFWE guest commit, live on stock PCSX2

**Date:** 2026-11-30 (America/Phoenix). **Platform:** unmodified stock PCSX2 **2.9.129 Linux**, original unmodified **GT3 USA 1.10** (PBPX-95503 / 8AA991B0), separately launched, owned and disposable emulator processes. **Research-only:** no `.pnach`, F9, Cabinet Manager, modified ISO, production automatic attachment, or borrowed i.LINK receive-frame buffer.

## Decision

**The specific integration test PASSED in a controlled disposable VM.** The previously proven guest-side native allocation + unchanged 2,736-byte PFWE/STATUS-ACK adapter + 14-hook guest commit were successfully reached using the later native-reserved bootstrap at `0x004B2C80`, rather than the disqualified original `receive_frames = 0x0049ED40` code cave. The guest executed all fourteen hook writes, actual GT3 i.LINK Battle started the native worker and transferred registered PFWE ownership, two synthetic-topology STATUS events were acknowledged with exact original GT3 76-byte effects, and replay was rejected without changing native status. A fresh stock process rejected a corrupted adapter before editing any of the fourteen hooks.

This is **not** qualification for arbitrary user-owned VM hot attachment, a global PCSX2-safe transaction, mid-commit/reset rollback, active-adapter memory release or two-physical-console multiplayer.

## Source integrity and complete guest build

The tested locally reconstructed guest source matches the following **seven committed Git blob SHA-1s** exactly:

| Audited PR source file | Git blob SHA-1 |
|---|---|
| `research/gt3/guest/native_adapter.S` | `a58c4e617235f2e89fa14ec85e1e396d11bd30c8` |
| `research/gt3/guest/rpc_passthrough.inc.S` | `6d1f52158d48973591a225062927be4bc067b012` |
| `research/gt3/guest/pfwe_handoff.inc.S` | `ebf8ed73ef9ed7b024e7d401075aa338d7d751dd` |
| `research/gt3/guest/pfwe_ack.inc.S` | `7e8b6da605552c7ed9cf9f2bdce37464d2fa9e1a` |
| `research/gt3/guest/late_worker_pfim.inc.S` | `9484d9cd758659257d35cac23d2b6fbfe55337bd` |
| `research/gt3/guest/guest_commit.inc.S` | `7e5b3ba0b596d4c975f869fa46dde3dfe0522475` |
| `research/gt3/guest/native.ld` | `99d51e389e5617e245656abf1cea19adfadb0326` |

The original PFWE adapter compiled at reference address `0x00AC4140`, generation `2151050042`, as **2,736 bytes** and historical FNV1a value **`0xCA4D9AB7`**, as required by the existing project tests. The combined image compiled to **3,472 bytes**, retained the original PFWE prefix exactly, placed `guest_commit_once` at native base **+0xAB0**, and contained fourteen audited original/replacement instruction triples. The live relocated image at `0x00933580`, generation `0x8C21F539`, had FNV1a adapter-prefix value `0x49E38F28` and exact combined image SHA-256 **`532e9a7ac0591110f93207490e3766761a9dab9ce1b96dc7f2937fe7ba03bdea`**.

Local independent focused tests of reference-prefix equality, two native arena relocations and generation variation: **3/3 passed**. A cross-path source-level regression was added to the PR as `tests/test_gt3_native_reserved_full_integration.py`; it does not exercise the live emulator and should be distinguished from the local three-test execution.

## Positive full installation: fresh stock PCSX2 PID 3257

1. Verified exact GT3 identity, original malloc instruction `0xFFB00000`, original PFWE registered server, complete original 14-hook inventory, and initialized native allocator.
2. Linux `PTRACE_SEIZE/PTRACE_INTERRUPT` positively stopped the actual EE CPU thread while stock PINE server remained responsive. EE scheduler accounting advanced **0 ns** during this bounded initial staging transaction. GT3 original native heap underwent **10** structurally validated host-side Rep edits reserving a private 32 KiB bootstrap block at **`0x004B2C80`**. The host sent the **1,024-byte** relocated bootstrap there via PINE.
3. PINE changed the **single** original malloc interception word at `0x0026C3AC`, then the tracing controller detached. **No PINE writes to the fourteen target hook sites.** There were zero writes to original `0x0049ED40` receive-frame RAM.
4. Actual GT3 executed the native-reserved bootstrap and its **own** `memalign(64,32768)` returned **`0x00933580`** with original allocated-Rep ownership markers. While the original malloc EE thread waited in the bootstrap, PINE initialized the second guest-owned block and sent all **3,472 bytes** of native resident/guest commit image into that allocation. Entire image readback matched and the original fourteen hooks were still unchanged.
5. PINE published **only a data command, 7**, to the bootstrap's relocated mailbox at `BOOT_BASE+0x2C8`. The guest commit validated its original PFWE context, native allocation markers, current 2,736-byte checksum, SIF queue idle state and fourteen original hook values. It executed all fourteen modifications inside the guest-side DIntr/EIntr section, requested EE cache flushing and returned success. Bootstrap completion was **phase 11**, all **14 proposed hooks** read back correctly, and the bootstrap itself restored the original `0x0026C3AC = 0xFFB00000`.
6. Emulator was alive after guest completion and exited **0** after owned cleanup.

This establishes real guest code execution/installation via the new bootstrap, not merely staged code readback.

## Failure injection: fresh stock PCSX2 PID 3336

The same native-reserved bootstrap and independent guest `memalign` succeeded. PINE staged and first verified the full resident, then deliberately flipped **one bit at image offset +0x40** before sending command 7. The guest rejected the corrupted prefix **before hook commit**, returned **phase 5**, preserved all **14 original integration hook values**, restored the original malloc instruction, and left PCSX2 alive; owned cleanup exited **0**. The helper code takes the original native `free` path; however, this particular integrated corrupt-image run did **not** separately trace free-list coalescence, so do not represent free-list ownership verification as newly proven here. The previous native-reserved explicit-abort trial recorded native coalescence separately in `reports/gt3-da02-linux-ee-ptrace-boundary-20261130.md`.

## Actual native PFWE worker, STATUS and replay: fresh stock PCSX2 PID 3421

A third independent owned/disposable stock PCSX2 VM repeated the full positive installation with identical byte-exact live resident image and the same fourteen proposed integration words. After dismissing the stock emulator's transient audio-output dialog, the guest was navigated through **GT3 Arcade Mode → i.LINK Battle**, showing the original i.LINK settings screen.

- Registered PFWE handler changed from original `0x0026E5C0` to resident `native_ignore = 0x009338D0`.
- Guest reported **handoff=1**, **worker ready=1**, **thread ID=21**, generation **`0x8C21F539`**, fault=0, heartbeat increasing.
- The publisher used a synthetic two-member topology with 64 bytes of two distinct eight-byte GUIDs (zero-padded) followed by **count=2, mask=3, trailing 0**, totaling 76 bytes. **Only one physical GT3 emulator ran.**
- Test STATUS event ID **1** yielded returned ACK **1**, matching returned generation and fault=0, event idle. The original GT3 **`0x004AB1F8..0x004AB243`** 76-byte native status block matched the first synthetic callback **exactly**.
- A different STATUS event ID **2** yielded ACK **2**, correct generation/fault=0, event idle and an exact 76-byte native status match again.
- Deliberate replay of ID **2** with a **third different payload** returned **fault 4**, retained ACK **2**, left the event state **1** (rejected, not retired), and **did not change the original native status block**. The worker had advanced its heartbeat and entered the fault state; there was no retry after this expected fault.
- Independent PINE requests each disconnected after use; a fresh IPC connection verified **same PID**, handler, generation, ACK 2, fault 4, and further heartbeat advance while stock PCSX2 was still alive. Owned emulator exited **0** after the research runner's controlled cleanup.
- Linux cgroup `memory.events`: `oom=0`, `oom_kill=0`.

## Full boundary and merge decision

**Now demonstrated with stock Linux PCSX2 in owned/disposable VMs:** no borrowed GT3 communication frame, no F9 or `.pnach`, guest-native adapter `memalign`, unchanged PFWE adapter payload via PINE, guest-executed 14-hook commit, guest self-restoration of the temporary malloc hook, corrupted prefix rejection before hooks, real i.LINK worker/handler handoff, native generation-bound STATUS ACK 1/2, exact native effects and replay rejection, PINE disconnect without PCSX2 termination.

**Still unqualified:** the *initial* native bootstrap block is **host-reserved by structural heap edits**, not allocated by native `memalign`, and is deliberately **not released**. Linux `ptrace` EE CPU-thread stop is a limited host execution boundary and not a continuous PCSX2-wide barrier against reset/savestate/IOP concurrency or an arbitrary already-compiled JIT block. The original malloc hot word is still patched once via PINE and is not a portable supported stock-PCSX2 transactional safe point. No validated rollback after an interrupted **partial** 14-hook write, active worker quiescence/handler restoration/free, trusted VM reset epoch or true two-emulator native multiplayer. FNV-1a is not authenticated image integrity. Existing production managed relay/PFWE/ACK implementation was **not changed**.

**Keep PR #38 draft and do not enable production automatic direct writable attachment on arbitrary user-owned emulator instances.** The next engineering gate is coordinated VM/reset/JIT exclusion and an independently verified rollback/recovery contract, plus safe native bootstrap retirement.

## Reproducible evidence

Archive: `gt3_da02_native_reserved_full_pfwe_live_20261130.zip`, SHA-256 **`4668eeee5a196b67b5d0cf91966b64698215b0ef0a3420c60b9fad82f5e623b2`**, **31 entries** including exact guest source/linker, bounded owned/disposable harness and callback publisher, unit tests, three live trial logs, stock PCSX2 emulation logs, post-disconnect observation and an i.LINK settings screenshot. Every included file has its SHA-256 in `manifest.json`. There is **no original game ISO, BIOS, proprietary CORE.GT3 or emulator binary**. Scripts have local environment paths and are strictly research-only, not product entry points.
