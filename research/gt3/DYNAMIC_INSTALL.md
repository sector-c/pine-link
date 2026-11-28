# Dynamic GT3 installation: research checkpoint

Scope: original GT3 USA v1.10 (PBPX-95503, 8AA991B0), local stock PCSX2. This branch is experimental and must not activate GT3 in the production registry.



## Current PFIM integration result (actual original GT3 game calls)

The stock original-game i.LINK proof has advanced beyond transparent SIF
call tracing. On disposable **EE recompiler** PCSX2 2.9.129 with original
GT3 USA v1.10, two native-owned guest adapter CallRpc entry points were
used by the *real game* at 0x0026E8F0 and 0x0026EBF0. A local bounded
host published completion words to the guest mailbox. Actual PFIM
synchronous control (selector 0, 8 bytes) and NOWAIT reset control
(selector 0x40000000, zero bytes) were observed.

The first asynchronous trial revealed that the original game may not
call CheckStatRpc again after a NOWAIT reset, leaving a successful
completed reply occupying guest PFIM slot state 1. The optional guest
adapter now retires a **completed and successful PFIM-only** control
slot when another PFIM request arrives and during *quiescent* worker
shutdown. It never automatically consumes PFIS frame data, poisoned
slots, failed results, mismatched IDs or pending replies.

A new independent stock-game trial using the corrected adapter
published and acknowledged **seven actual original GT3 PFIM requests**
in sequence IDs 1..7, alternating selector 0 and 0x40000000. IDs
3, 5 and 7 demonstrated reuse after completed NOWAIT requests.
The bounded trial ended with a further ID 8 pending, so it **did not
attempt a live native free**. All eleven original game SIF call-site
words were restored under a paused VM and verified after resuming,
then the disposable emulator was terminated. This is real game
PFIM control interception, **not** actual linked multiplayer.

See [the full real PFIM report](../../reports/gt3-stock-native-pfim-real-live.md).
The repository includes a strict last-eight-register
sif_trace.py verifier, guest/rpc_trace.inc.S, and bounded
real_pfim_control_host.py proof host with synthetic safety tests.
These do **not** constitute a production dynamic installer,
a two-peer relay, full PFIS/PFWE integration, a qualified exclusive
bootstrap or hot-uninstallable game extension.

## Current real-game SIF integration checkpoint (2026-11-27/28)

In addition to the controlled native-owned adapter lifecycle proof, the
**original stock GT3 game itself** has now executed native-owned
per-call-site SIF pass-through hooks during Arcade Mode → i.LINK Battle in
**both the EE interpreter and EE recompiler**. No modified ISO, modified
PCSX2 binary, global SIF intercept or production registry entry was used.
See [the complete real-menu results](../../reports/gt3-stock-native-sif-hook-live.md).

Both independently disposable VM runs allocated a 64-byte-aligned 32 KiB
block through the game's native heap, loaded 11 audited pass-through
landing functions inside it, and restored the temporary unowned bootstrap
buffer **before actual game navigation**. Under Paused VM status, all 11
original GT3 i.LINK driver JAL words matched and were rewritten to those
per-site landings. Each landing increments a counter then **jumps to the
same original sceSifCallRpc or sceSifCheckStatRpc function**, not the
host's replacement relay. After selecting the original i.LINK menu,
both CPU modes observed **four sites reached**:

- sceSifCallRpc at 0x0026E8F0 and 0x0026EBF0 (one call each).
- sceSifCheckStatRpc at 0x0026E8AC and 0x0026EBB4 (one call each).
- Seven other originally targeted sites remained unhit in the tested
  time window. The recompiler saw nonzero original PFIM/PFIS SIF server
  bindings, but no completed linked gameplay.

Both experiments subsequently paused, restored and read-verified 11/11
original SIF instructions, resumed and rechecked the original code before
terminating the disposable emulator. **Neither test frees the observer
arena while the live game may retain references**. This is demonstrated
original-game hook reachability and RAM restoration, not validated JIT
invalidation, same-session hot free or actual relay interception.

The fail-closed **paused_sif_transaction.py** implements strict
preconditions and one-time installation/restoration logic for that exact
original-SIF observer, including native Rep metadata, relocated ELF
machine bytes and 11 original call sites. It never resumes the VM
automatically or authorizes native free; a PINE partial-write fault
invalidates the transaction. New negative offline tests cover these
rejection boundaries.

Next **uncompleted** acceptance gates: an **exclusively owned bootstrap
boundary**, normal game-level PFIM/PFIS redirection and PFWE callback
integration, explicit EE cache coherency/guest quiescence for the
recompiler, same-session hook/worker deletion and native free, and two
real original-game peers completing i.LINK menu synchronization, races
and reentry. Avoid claiming the pass-through observation meets those.

## Reported live evidence (not independently reproduced here)

- Native page manager transitions from `ar/top` to `ar/connect`; countdown starts at 540 frames and times out normally without nodes.
- Original heap base 0x004B2C10. Native allocation returned 0x01D205C0 (64-byte aligned, 4096 bytes), with allocation marker 0x504C4131.
- A 64-byte routine in that allocation executed with marker 0x504C4132.
- Callback and temporary buffer restored; allocation returned to the native free list; 17/17 original instruction words matched; menu reentry and clean exit reported.
- The initial bootstrap used an inactive race-frame buffer. Empty contents alone are not proof of exclusive ownership. The full adapter was not installed.

## Open gates

1. Retain exact proof script, assembly, identity, callback discovery and repeatable traces; distinguish observed pointers from stable revision anchors.
2. Eliminate dependence on fixed mailbox addresses and module-global layout mutation. Test independently allocated arenas in multiple endpoints.
3. Establish a supported, reversible boundary for native RPC routing. The modified-core proof replaced eleven direct call sites, suppressed physical callbacks, and started a worker at binding. A menu callback alone does not replace these pathways.
4. Qualify worker shutdown, pending replies, menu exit, emulator reset and host disconnect before claiming hot removal.
5. Repeat with stock PCSX2, unmodified media, no PNACH, two consoles, a full race and clean reentry; qualify larger sessions separately.

Do not distribute game binaries or claim stock-image gameplay from the allocation marker alone.

## Development branch validation

The mailbox host now accepts a separate validated layout for every endpoint. The legacy launcher passes its old fixed layout explicitly instead of mutating module globals. This is a host-side prerequisite, not proof of dynamic allocation ownership.

The guest linker accepts a different code address and the assembly accepts both halves of the mailbox address. The offline `build_guest.py` utility validates a proposed arena and executable segment, without connecting to PCSX2.

Proposed arena: 0x8000 bytes, 64-byte aligned. Code occupies the first 0x1000-byte reserved range, mailbox begins at +0x1000, worker stack occupies +0x3000..+0x7000. The reported 4096-byte allocation is not enough for the existing worker stack alone. Do not use an observed address as evidence that this larger arena exists.

Offline verification in this session (clang/LLD 17):
- Legacy 880-byte load segment SHA-256 `2959b1e56f1e78abf4b15dc76c3dd84d9e300b39491b14f5736041907f58a127` matches the earlier experimental report.
- Example relocation at 0x01d205c0 produced a 912-byte segment, SHA-256 `36cd034780bdc9b7077b744b1c00ab406bf34bf5ac23f388f3759e79f5e84e34`.
- Second example at 0x01801000 produced a 912-byte segment, SHA-256 `ceddd60efd1c99e0b3f81fe85aee94d2ef5b0f65f0905fb62aa0d0ac23dc7048`.
- Assembly was locally transcribed with comments removed; the legacy byte hash verifies equivalent instructions. No ELF was run in an emulator.
- `python -m unittest -v tests.test_gt3_mailbox_host tests.test_gt3_guest_build`: 15 passed. Local Python source and test blobs matched the committed GitHub blob SHA values.

The earlier checkpoint overlooked the nested TC3 source archive, which in fact contains a runnable PCSX2 Linux AppImage and a BIOS. See the corrected source inventory and live stock observations below. The prior dynamic proof assembly/script was not recovered. No live memory writes, instruction replacement, worker start/stop, or gameplay were attempted in that checkpoint.

Remaining decisive gate: verify a reversible RPC routing boundary in an unmodified live guest. The offline builder does not solve this. Retain the actual prior bootstrap proof before further live experiments. The existing worker never exits, so no dynamic allocation containing it may be freed until a separate, tested shutdown protocol exists.


## Stock PCSX2 read-only observation tool

`research/gt3/observe_stock.py` is a research-only, **read-only** probe for
PBPX-95503 / 8AA991B0 / 1.10. It checks the running VM PINE identity and 14
original executable instruction words before sampling the native EE session
state, driver pointer, sequence, node count and node mask. It rejects mismatched
revisions and bad anchors. Strict programmatic calls reject changed watched
fields; the CLI diagnostic mode records those before/after changes in
`unstable_fields` and retains `installation_allowed: false`, so changing race
sequences do not prematurely stop a read-only observation.

From the repository root, with a stock GT3 session already running and local
Unix PINE socket(s) enabled:

```sh
python -m research.gt3.observe_stock --samples 20 --interval 0.5 /path/to/pcsx2.sock
python -m research.gt3.observe_stock --samples 20 --interval 0.5 /path/a.sock /path/b.sock
```

A sample is JSON with `lifecycle: "unclassified"` and
`installation_allowed: false`. This is intentional: the state words have
not been qualified against repeated real menu entry/exit, racing or disconnect.
Matching double reads also are **not** coherent snapshots: PCSX2 can advance
between reads, and there is no native compare-and-swap in PINE. This tool never
calls a PINE write method, attaches an adapter, modifies an ISO or attempts an
installation. All addresses are US 1.10 research anchors, not universal GT3
signatures. Existing modified-core guests will fail the original-code anchors.

Offline tests `python -m unittest -v tests.test_gt3_observe_stock`: 9/9 passed
locally on Python 3.13 using simulated endpoints. No stock PCSX2 session was
run for this addition. GitHub Actions on the research branch now defines jobs
for the full Python suite (3.10/3.13) and two repeatable offline relocations;
a successful workflow cannot qualify live ownership, native RPC routing or
guest-worker cleanup.


## Recovery inventory for the resumed research workspace

- Local toolchain: Python 3.13.5, clang 17.0.0 and LLD 17.0.0 on Linux x86-64.
- User-supplied GT3 USA v1.10 7z volume parts 001..007 were present. A
  libarchive header read identified a single ISO entry of **3,878,649,856**
  bytes. That original extraction attempt was incomplete, but the later
  source-recovery session completed extraction, hashing and live boot; see below.
- `PCSX2LinuxDepend.zip` contains Linux dependency packages, not a
  verified executable PCSX2 build. However, a separate nested source archive
  contained the runnable PCSX2 AppImage and a BIOS, which were recovered and
  used in the follow-up verification below.
- The prior dynamic allocator's exact bootstrap assembly, proof script and
  full raw logs were not recovered from the tracked GT3 research branch.
  The previous observations in this file remain historical reported evidence.
- The standalone modified-core PoC therefore was **not** reproduced during
  this continuation. No proprietary binary or extracted ISO is committed.
- The research CI workflow runs the full Python suite on 3.10 and 3.13,
  plus offline two-address guest builds on Ubuntu. See the branch's Actions
  history for the **current commit's** result; CI never bootstraps a VM.

These are explicit environmental blockers, not completed dynamic installation
qualification. Do not advance to a live write or worker start on the strength
of an archive listing or host-side test pass.


## Corrected local source inventory and stock live verification (2026-11-27)

The previous no-PCSX2/no-BIOS finding was **incorrect**: inspection of
`TC3-Decomp.7z.001` through `.005` (combined, nested 7-Zip archive)
revealed `pcsx2-v2.9.129-linux-appimage-x64-Qt.AppImage`,
`pcsx2-2.9.129.zip`, `scph39001.bin`, and a Linux 7-Zip binary package.
`PCSX2LinuxDepend.zip` is a dependency package collection, not the source
of the emulator binary. The nested archive also includes TC3 tools and
sources, but it did not supply the GT3 dynamic allocator's original exact
bootstrap experiment script and raw trace.

Private source verification (no proprietary material committed):

- Fully extracted original ISO size: 3,878,649,856 bytes.
- Original ISO SHA-256:
  `0946bb943a766d0afe057fbff5aa96132b16a797f3e3edc985a3b6d2f3afee0e`.
- `SYSTEM.CNF`: boot executable `PBPX_955.03`, version `1.10`,
  NTSC mode. `CORE.GT3` SHA-256:
  `fdcea2aa43231873592adee0fb96499f2e40979e0269191af1eafcf95da12b0b`,
  matching the original hash in `native-patch-plan.json`.
- PCSX2 executable reports 2.9.129. A recovered BIOS was recognized as
  USA v01.60 (2002-07-02). BIOS and image remain private.
- Two separate `-datapath` profile directories initialized successfully
  under a Linux virtual X display. Both stock ISO sessions booted and exposed
  independent Unix-domain PINE sockets: `pcsx2.sock` (slot 28011) and
  `pcsx2.sock.28012` (slot 28012) under a private `XDG_RUNTIME_DIR`.
- Both PINE instances returned running identity
  (`PBPX-95503`, `8aa991b0`, `1.10`) and all **14/14** original
  EE instruction anchors matched in read-only memory checks.
- The first console used the emulator's default compatibility-patch setting;
  the second explicitly disabled `EnablePatches`. The log still listed
  internal game patch definitions, but with compatibility patches disabled
  the emulator reported they were not enabled. The **ISO was unchanged**.
  Future strict original-code trials should disable compatibility patches
  consistently on both consoles.
- At sample time the native `session_state`, `sequence`, `node_count`
  and `node_mask` watched words were zero. These **do not** classify a
  menu state, a connected session or an active race.

This newly establishes two working **stock-PCSX2 boots and read-only PINE
connections**, not an installed adapter, native allocation, RPC interception,
race or lifecycle qualification. No GT3 guest writes were attempted.
Keep all BIOS, ISO and original executable bytes out of Git.


## Native RPC, ownership and worker shutdown continuation

### Recovery provenance

The uploaded five-part TC3 source archive contains PCSX2 2.9.129, PS2SDK,
PINE, PCSX2-MCP, coney, PS2Recomp and TimeCrisis3-Native. Five nested research
ZIPs were searched by file names and text content for GT3, PBPX-95503, the
reported allocation address, dynamic allocation proof markers and PiNE.LINK;
no original GT3 bootstrap script or raw allocation traces were found.
The earlier 4 KiB allocation at 0x01d205c0 and two PLA1/PLA2 marker
observations remain **historical reported evidence**, not recovered source.
Any new experiment must be labeled a reconstruction, not the exact original.

### Original image and scoped native SIF calls

Run read-only original-code validation on a privately extracted original
CORE.GT3:

    python research/gt3/hook_audit.py /private/CORE.GT3

The supplied original core passed **17/17** original patch instruction checks
and **7/7** EE thread/syscall wrapper checks. Whole-core static scanning found
76 direct sceSifCallRpc and 12 direct sceSifCheckStatRpc sites. The modified
core proof redirected only **7 CallRpc and 4 CheckStatRpc** sites within the
GT3 i.LINK driver. The remaining 69 and 8 sites serve other native functions
and must be left alone. A global SIF hook is therefore not an acceptable
replacement. The audit verifies the original core SHA-256, embedded signature
and original instruction words; it never connects to an emulator or writes.

Dynamic relocation can now derive proposed JAL words from **real ELF symbols**,
rather than reusing the old fixed offsets:

    python research/gt3/build_guest.py --base 0x01801000 --size 0x8000 --output /tmp/gt3.elf
    python research/gt3/reloc_hooks.py /tmp/gt3.elf

The report is deliberately dry-run and installation_allowed remains false.
The proposal covers only 11 driver SIF calls, not callback suppression,
thread startup, live hooks, JIT flush or allocator ownership.

A new stock PCSX2 read-only session confirmed that PINE may report the
correct GT3 identity before the EE core has loaded: initially all 24
baseline words were zero; after load, **24/24** matched. To repeat that
read-only preflight with a bounded wait:

    python -m research.gt3.live_hook_probe --seconds 60 /path/to/pcsx2.sock

Identity plus two matching reads is not a coherent guest-frame snapshot and
does not authorize runtime interception.

### Optional cooperative worker prototype

The new guest assembly macro GT3_COOPERATIVE_STOP defaults to 0. Building
with --cooperative-stop enables a separately compiled, **experimental**
draining worker. The legacy worker build remains the default. The guest
mailbox proof section starts at mailbox + 0xb00; existing offsets +0x00,
+0x04 and +0x08 retain the magic, readiness and heartbeat. Optional words
are +0x0c stop request, +0x10 worker phase, +0x14 recorded EE thread ID.

Worker phases: 1 running, 2 draining, 3 ExitThread attempted, 4 unexpected
return. After a requested stop, the worker ceases new callback pumping,
checks both guest RPC slots and the callback event mailbox are idle, then
calls the original EE ExitThread syscall veneer (0x00285a90, syscall 0x23).
**Phase 3 is written before ExitThread. It proves neither termination nor
that the worker stack is safe to free.** Original code confirms the
CreateThread (0x20), DeleteThread (0x21), StartThread (0x22), ExitThread
(0x23), and ExitDeleteThread (0x24) ABI. The proposed non-worker reaper
must use ReferThreadStatus (0x30), verify THS_DORMANT (0x10), DeleteThread,
verify the result, restore hooks and synchronize guest instruction caches.
No such live guest controller is implemented or qualified.

A future integration must also block NEW RPC calls/callbacks before shutdown;
an idle memory sample by itself is racy. The current experimental stop
variant is not a safe live hot-uninstaller. Do not send its stop word to
a live game yet.

The offline lifecycle_gate module formalizes the strict release sequence:
native-owned allocation, running, draining, exit reported, verified thread
deletion, original instruction restoration with cache synchronization, and
confirmed native free. A disconnect faults the lease. It checks two
independent emulator address spaces and prevents same-endpoint overlapping
leases. This is a synthetic safety model and performs no guest operations.

The guest Arena builder now rejects any proposed base below the
64-byte-aligned original GT3 native heap start 0x004b2c40. It still cannot
verify that a native allocator owns any accepted 32 KiB region. The
historical 4 KiB allocation is insufficient for the current adapter.

### Remaining decisive live experiments

1. Reconstruct the missing bootstrap **with new provenance**, discover the
   native allocator and verify repeated 32 KiB allocations/releases on both
   stock endpoints. Demonstrate ownership beyond an observed address.
2. Validate the 11 driver RPC call replacements, physical PFWE callback
   suppression boundary and safe live guest instruction-cache transitions,
   without affecting unrelated SIF functions.
3. Implement a callable non-worker reaper, correct pending request/callback
   shutdown, native hook restoration and verified thread deletion.
4. Only after those gates pass, test ordinary menu exit and repeated reentry
   with no emulator restart; then progress to live stock multiplayer.

This continuation performed no live writes, native allocator invocations,
guest instruction replacement, or linked gameplay. GT3 remains outside
the production registry.


## PCSX2 PINE cache boundary and cooperative-stop corrections

### Source-verified limitation

Examined the uploaded PCSX2 2.9.129 source, not an inferred emulator API:

- pcsx2/PINE.cpp routes MsgWrite32 to vtlb_ramWrite<mem32_t>.
- pcsx2/vtlb.cpp implements vtlb_ramWrite by std::memcpy into mapped RAM.
  No explicit EE-recompiler invalidation or guest instruction-cache flush
  occurs in this write function.
- The PINE command set has no atomic compare-and-write or call-guest-routine
  command. Validation, writing and guest execution are not one transaction.

Consequently, successful PINE readback of a modified instruction does **not**
prove that the recompiler executes it. No unmodified-game code patch is
authorized by this research.

### Stock EE interpreter boot (read-only)

A separate disposable profile disabled EE recompiler with
[EmuCore/CPU/Recompiler] EnableEE = false, and disabled compatibility
patches. PCSX2 2.9.129 explicitly logged that the EE recompiler was disabled.
The original unmodified GT3 US 1.10 ISO booted, PINE slot 28013 returned the
exact running game identity, and original instruction anchors sampled after
initialization matched 4/4 at about 8 s (0/4 at about 2 s and 2/4 at about
6 s). No guest memory writes or allocator calls were attempted. This is an
interpreter-boot feasibility observation, not a proof that code injection or
live multiplayer works safely.

### Conditional worker fixes

The --cooperative-stop assembly variant now checks the stop word both
before a new rpc_call and immediately before publishing its guest request.
It also drains a previously published PFWE callback during shutdown;
otherwise waiting for an event that the worker stopped consuming could
deadlock forever.

The optional native_bind claims a starting state (2) before creating the
worker, reducing repeated *sequential* bind attempts while ready is not yet
published. An invalid thread ID poisons readiness (4), rather than retrying.
Concurrent EE callers still require a real native serialization boundary.

The default original PoC variant does not include these conditional changes.
Offline CI tests both build variants at two relocated addresses and validates
actual linked MIPS instruction words, including two stop gates and the extra
callback drain. These changes do not establish thread deletion, guest cache
synchronization, allocator ownership or hot removal.


### Host RPC relay fail-closed preflight

The experimental MailboxHost now checks **all endpoints and both RPC lanes**
before submitting any new request to RpcBus. This prevents a malformed second
endpoint from partially advancing the first endpoint's host-side bus state in
the same polling cycle. Each candidate's header is sampled again before bus
submission, although PINE still has no atomic compare-and-swap, so a race with
a concurrent guest modification remains possible.

Any encountered mailbox, RPC, PINE or publication error now latches the host
session in a faulted state and closes its bus. Further calls fail immediately:
no implicit reconnect or replay after an uncertain partial write. A verified
disconnect restoration procedure is still needed before automatic restart
can be considered. The new tests simulate a poisoned second console, a bad
second payload and a lost PINE connection while publishing a reply. No live
race or multi-console session is claimed by these synthetic cases.


### Exact legacy modified-core adapter build

The original fixed-layout modified-core proof uses **code 0x004c0000**
and **mailbox 0x004d0000**, not code+0x1000. Running the new dynamic
builder at 0x004c0000 alone is therefore **not** a compatible reproduction.

The builder now requires an explicit legacy flag:

    python research/gt3/build_guest.py --legacy-modified-core --base 0x004c0000 --size 0x8000 --output /tmp/gt3-legacy.elf

This pins the old fixed mailbox, rejects --cooperative-stop and checks that
the built legacy **load-segment** SHA-256 matches the historical 880-byte PoC:
2959b1e56f1e78abf4b15dc76c3dd84d9e300b39491b14f5736041907f58a127.
The 0x8000 size in the offline command is a validation placeholder; the
modified-core proof actually reserved code and mailbox using its private
patch plan rather than a native-owned heap allocation. The legacy mode is
not an installer and must not be used on an original stock guest.

The legacy modified-core launcher now validates the exact parsed PINE
(serial, CRC, version) tuple and running VM status; it no longer accepts
arbitrary reply byte streams containing those identifiers as substrings.
This does not extend launcher support to stock unmodified games.


### Per-console mailbox allocation generation guard

The experimental MailboxHost accepts optional nonzero 32-bit
session_tokens, one per distinct console. When supplied, it verifies
mailbox proof +0x18 matches the expected token on every preflight and
before publication. Mismatches fault the entire relay and prevent retries.
The original legacy modified-core relay does not require tokens.

This prepares a contract for a **future guest-side native installer** to
write fresh tokens after allocating/clearing separate owned arenas.
The host currently does not invent, publish or overwrite a token, and
the guest proof alone cannot authenticate native heap ownership.
Do not claim a dynamic native allocation merely because the marker and
token can be read back. Read/write atomicity and a verified guest teardown
controller remain unresolved.


## Controlled stock GT3 native allocation milestone

The reconstruction reached a live proof after the earlier offline checkpoints.
See [the detailed experiment record](../../reports/gt3-stock-native-alloc-live.md)
and the opt-in source in `live_native_alloc.py`.

On user-supplied original USA 1.10 media in stock PCSX2 2.9.129,
the EE guest called its own `memalign(64, 32768)` and returned the
64-byte-aligned pointer `0x0098EF00`. The allocator header was marked
allocated. A seven-instruction marker routine placed in that **owned block**
executed and returned a PLA2 marker. The guest then invoked the original
native free routine; the allocation markers cleared. The single temporary
hook and 1 KiB staging area were restored and read-verified. The complete
sequence passed in independent disposable EE-interpreter profiles and a
recompiler-enabled profile. The one-shot runner requires an exact approved
guest bootstrap SHA-256 and explicit `--allow-disposable-writes`.

This proves a stock-game native allocation, returnable guest-code execution
and native release are **feasible**. It does not prove simultaneous
multi-console allocation, ongoing adapter code execution, safe ownership
of the **temporary unallocated staging buffer**, instruction-cache
coherence for previously JIT-compiled code, native RPC interception or
worker thread teardown. No full adapter was installed, no native i.LINK
race was observed, and the game image and BIOS were never committed.

Next qualification gate: move the temporary bootstrap into an exclusively
owned lifecycle context, then install the relocatable adapter under safe
synchronization and verify guest thread creation, dormant-state checking,
deletion, callback drain, restored hooks and native memory release. A
recompiler-enabled one-shot marker success does not eliminate those gates.


## Full relocated adapter + worker deletion: controlled live result

The earlier next step is now **completed as an isolated stock-PCSX2 proof**.
See [the new detailed evidence](../../reports/gt3-stock-native-adapter-lifecycle-live.md)
and the guest source fragments `guest/adapter_lifecycle_stage.S` and
`guest/adapter_lifecycle_probe.inc.S`.

Under PCSX2 Linux 2.9.129, original GT3 USA 1.10 and private BIOS, both a
normal EE-recompiler profile and a separate EE-interpreter profile passed:
a native `memalign(64,32768)` allocation; actual relocatable adapter
`rpc_call`/`rpc_check`/`callback_pump` execution from allocated code;
synthetic PFIM request/completion, PFWE callback and PFIS 124-byte
request/992-byte reply; the real adapter worker started on its owned 16 KiB
stack; host stop requested with no pending requests; EE kernel observed
THS_DORMANT; a separate guest thread deleted worker ID 13 and observed
status zero afterward; the original *temporary bootstrap* malloc hook was
restored and read-verified **before native free**; the guest captured actual
allocator free-list coalescing during native free, and the unowned temporary
1 KiB staging code was restored/read-verified afterward.

The **exact release check matters**: after freeing an allocation GT3 can
immediately reuse/coalesce its allocator headers. Re-reading the old Rep
header from PINE after the original malloc resumes cannot prove failure or
success. The new bootstrap records its predecessor's chain and free-list
words **on the guest before and after calling free**, and host validates
this before declaring the release.

Remaining critical blockers are different from the initial roadmap:
normal i.LINK menu lifecycle ownership and setup; removal of the
**unowned temporary staging region**; full reversible installation and cache
synchronization of **11 game RPC call sites** (none were patched in this
proof); PFWE integration with native callbacks; unexpected
disconnect/reset and repeated activation without emulator restart;
two simultaneous real competing consoles exchanging native game messages;
and complete races. The new proof uses controlled synthetic host replies
and cannot establish those larger claims.

No proprietary ISO, BIOS, modified CORE.GT3, guest ELF, or emulator binary
has been committed. The normal game image and production protocol registry
remain unchanged.


## Two-site real-PFIM bridge preflight and exclusive-entry negative result

The positive controlled real-game result remains **seven native-owned PFIM
requests acknowledged in a disposable stock PCSX2 recompiler** (details in
[the original PFIM report](../../reports/gt3-stock-native-pfim-real-live.md)).
No new simultaneous multiplayer, PFIS game frames, PFWE live callback,
same-session hot free or safe original i.LINK reentry was demonstrated.

To make that verified narrow behavior more reproducible, the research-only
`paused_pfim_bridge.py` provides a one-use, two-stage paused-VM transaction:
it checks the exact 11 original GT3 SIF JAL words, linked and machine-audited
pass-through landings, actual relocated `rpc_call` MIPS prologue and
completed-PFIM NOWAIT-retirement instructions, the native 32 KiB Rep
allocation header, guest identity, zero counters and idle PFIM/PFIS/PFWE
slots. Only **0x0026E8F0** and **0x0026EBF0** are redirected to real
`rpc_call`; nine other original i.LINK sites preserve the original SIF.
The host never supplies a caller-visible 'safe to free' status. It never
pauses/resumes the VM, loads guest code or initializes an allocator. A
partial write latches an unrecoverable transaction fault. Normal restoration
requires all guest mailbox states idle, the VM paused and a verified
11/11 original JAL readback.

The transaction has **ten targeted synthetic fault/recovery tests passing
locally**. A real compiled LLVM MIPS ELF containing the adapter and eleven
audited pass-throughs also passed the `verified_pfim_entry` and complete
11-site offline machine-code verifier with a 0x01801000 relocation. The
GitHub workflow additionally cross-compiles and audits this entry at both
previously supported relocation bases. This is **not** a newly validated
live execution of the standardized transaction wrapper; the seven real-game
PFIM messages were completed by the previous disposable private test harness.

The built-in PCSX2 debugger was also investigated as an alternative to the
**not exclusively owned 1 KiB staging buffer**. The debugger exposed EE
register editing, but the experimental jump into GT3 native memalign did
**not** reach a verified guest return or produce provable native allocation,
and the disposable VM was terminated. Details in
[the negative exclusive-entry experiment](../../reports/gt3-stock-debugger-allocator-negative.md).
Therefore the exclusive bootstrap and ordinary hot-installation blockers
remain open. A debugger UI and register edits do **not** create an
atomic/qualified guest function-call entry point.

The broader next integration gates are real two-peer PFIS and PFWE traffic,
preserving the game's callback registration and original IOP behavior, and
a quiescence plus JIT-cache synchronization boundary strong enough to
restore all hooks, delete the worker and native-free memory **without**
restarting the running game. Do not enable GT3 in the production registry.


## No-borrowed-staging native heap research and real i.LINK call-through (2026-11-28)

A new strictly **disposable** experimental path avoids the temporary
unowned 1 KiB executable bootstrap by working on the actual GT3 allocator's
Rep links while the EE VM is paused. It is a **host-side structural heap
transaction**, NOT an invocation of native `memalign` and NOT a production
allocator. It requires the original US 1.10 identity, an expected global
allocator object and free-list shape, reciprocal neighbors, suitable
64-byte-alignment split, and repeated stable paused snapshots. The source
is `research/gt3/native_heap_experiment.py`; synthetic rejection/rollback
tests are in `tests/test_gt3_native_heap_experiment.py`.

The fresh stock PCSX2 trial **28043** used that transaction to reserve a
32 KiB aligned block at `0x00FCF840`, verified all metadata, and reversed
all eleven changed metadata words **without ever resuming or using the
block**, after which GT3 resumed normally.

A separate original GT3 trial **28044** used the technique to reserve a
32 KiB block at `0x0098EF00`, loaded original-SIF-preserving pass-through
code inside it, and installed exactly eleven GT3 i.LINK call-site JALs
under pause, without a borrowed executable staging buffer. GT3 subsequently
navigated to Arcade Mode > I.LINK Battle and executed four real monitored
call sites. The host paused the game, restored all eleven original JALs,
read-verified them twice, resumed and verified all eleven originals again.
The game was still running before controlled disposal.

**The block was NOT freed after guest execution.** GT3's free-list head
changed to `0x01D28580` during the session, and a previously free tail
Rep had become allocated by normal game activity. Replaying an old
allocation-time snapshot would corrupt the live heap. Even after restoring
the SIF call sites, PINE cannot prove no guest thread has an in-flight
return address into the adapter; freeing executable memory remains unsafe
without a qualified quiescence barrier. The disposable VM was terminated
instead. See the detailed
[28043/28044 experiment record](../../reports/gt3-stock-no-staging-native-heap-28043-28044.md).

This means **no borrowed staging** and **real four-site game call-through**
have both been demonstrated in a controlled experiment, while
**safe same-session hot release, native menu-owned lifecycle, recompiler
invalidation, real multi-console PFIS/PFWE and production installation
remain open**. No routine in this research is authorized for general
save games or unattended network sessions.


## Stock EE recompiler: no borrowed bootstrap + first real PFIM controls

An additional disposable stock GT3 EE-recompiler test combined the
**paused native-heap metadata reservation** with the **actual two-site
real PFIM hook bridge**, while keeping the other nine i.LINK driver sites
original-SIF pass-through. This avoided the former borrowed/unowned
1 KiB executable staging buffer entirely. The host reserved an aligned
32 KiB block at `0x004CED80` and loaded/verified the real 1,600-byte
relocatable guest. All eleven JALs were installed under Pause, followed
by normal GT3 Arcade Mode → I.LINK Battle controller navigation.

This **did execute real native-owned PFIM interception without a borrowed
staging buffer**: original guest request ID 1 (selector 0, 8 bytes,
payload 0x240/0) and request ID 2 (NOWAIT selector 0x40000000,
no payload) were both acknowledged. The native heap was reserved by
host-side paused *Rep metadata mutation*, **not** by the game's own
memalign function. It remains a narrowly invasive disposable experiment,
not a qualified automatic allocator.

The trial also exposed a critical unsolved host-lifetime failure. Its
bounded test responder ended, and the guest issued **synchronous
request ID 3** afterward. Without a responder the guest timed out and
poisoned PFIM slot state 4. The host refused to reset the guest-owned
state, and the disposable VM was terminated without same-session JAL
restoration or native memory free. A second disposable attempt reached
the installed state but did not navigate to a qualifying PFIM call before
its bound; it too was terminated without a hot-free claim.

See [the exact positive and negative evidence](../../reports/gt3-stock-no-staging-pfim-28045-28046.md).

`real_pfim_control_host.py` has been tightened accordingly: its bounded
`run()` result now explicitly reports `guest_producer_quiesced: false`,
`safe_to_detach_host: false` and requires disposable VM termination
if the responder stops. Its CLI returns nonzero rather than reporting a
cleanly detached session. A new synthetic test asserts this behavior.

**The remaining live integration gate is a producer-quiescence and host
continuity protocol**, not merely a longer polling timeout. Only after
the real game cannot issue another call, all RPC/callback slots are idle,
in-flight return addresses and EE JIT execution are qualified, the
worker is deleted and original hooks restored, may native-owned arena
free be attempted within a running VM. Real PFIS/PFWE two-console
traffic and completed race sessions remain unverified.


## Generalized no-staging allocator and EE recompiler call-through (2026-11-28)

A further stock JIT experiment resolved why the first host-side heap
transaction failed on early EE-recompiler boots: GT3's native free-list
head can have **zero nextFree** and only **16 bytes** of alignment
slack. The original allocator handles that case by **sliding the Rep
header** and absorbing the 16-byte gap into the predecessor, not by
creating a new small free Rep. The new research-only
`native_heap_general.py` models that documented behavior as well as
gap-zero and split-free-gap cases, with reciprocal link checks and a
bounded free-list walk. Synthetic tests cover the resulting layouts.
It is still **host-side allocator metadata manipulation**, not native
guest `memalign`.

A paused-only stock EE-recompiler run (28052) reserved an aligned 32 KiB
block at `0x004B2C80`, verified the native allocated Rep, restored all
ten changed metadata words **before resuming**, then resumed the original
game successfully.

A second disposable stock recompiler run (28053) used the same
no-borrowed-staging approach to reserve an aligned 32 KiB block at
**`0x004CED80`**, compiled the actual GT3 adapter and audited
original-SIF pass-throughs into that block, and installed all eleven
researched i.LINK JALs under pause. GT3 navigated through its original
Arcade Mode menu to **I.LINK Battle**, executing four pass-through
call sites. The resulting ELF separately passed the strict
`sif_passthrough.manifest` machine-word audit. All eleven original JALs
were restored while paused, then verified again after the game resumed.
The guest continued running until the disposable process was terminated.

**No safe native free occurred in that resumed session.** The live game
modified allocator links after activation, and PINE offers no proof that
guest threads have no in-flight return addresses into the arena. Both
host-side allocator reversals and guest memory free must remain disabled
after unknown live activity. This new proof does **not** establish JIT
invalidation for arbitrary original code, all eleven hooks executing,
multiplayer frame relay, or production menu reentry.

See the [live no-staging JIT evidence](../../reports/gt3-stock-no-staging-jit-28050-28053.md).
The next release-blocking engineering need is a guest execution
quiescence barrier tied to i.LINK activation/deactivation, then native
thread reaping and **guest-owned** allocation release. PINE readback
cannot replace that barrier.


## Latest milestone: two real GT3 consoles, resident PFIM and full protocol research (2026-11-28)

Two independently running **stock PCSX2 2.9.129 EE-recompiler GT3
USA v1.10** consoles (28060/28061) were both equipped under pause with
private 32 KiB **host-reserved GT3 native-heap** arenas, relocated real
PFIM \`rpc_call\` at the two observed game-native CallRpc sites and
nine original-SIF-preserving driver pass-through landings. An attached
two-peer \`ResidentPfimHost\` was started *before* either VM resumed.
Both original games reached **Arcade Mode → I.LINK Battle**. Each generated
six original-game PFIM requests, alternating synchronous selector zero
(8 bytes \`0x240, 0\`) and NOWAIT selector \`0x40000000\` (0 bytes).
The resident host delivered **six replies per console, twelve total**,
without a poisoned slot, restart, unexpected writer or altered hook.
Both VMs were disposed when the bounded research run ended; no live
hot-free or production installation was attempted. See
[two-console live PFIM evidence](../../reports/gt3-stock-two-console-resident-pfim-28060-28061.md).

This is **NOT a completed linked multiplayer session**. PFIM control
requests were acknowledged independently, without original-game PFIS
124-byte frame transfers or PFWE callback delivery across peers. The
new \`persistent_pfim_host.py\` is deliberately limited to the exact
two real observed PFIM request shapes, enforces monotonic IDs and
cross-peer preflight, and refuses detach while instrumented guests
may still execute. It does not authorize native free.

For the full protocol, \`full_driver_plan.py\` now derives the
**14 original EE hook words** from actual relocated guest ELF symbols:
seven native-driver CallRpc sites, four CheckStatRpc sites, two PFWE
physical callback address-construction words and one driver
\`native_bind\` JAL. \`full_resident_host.py\` is a separate opt-in
**offline/synthetic research host** using \`RpcBus\`, PFIM/PFIS slot
semantics, PFWE event queues, deferred worker proof and fault latching.
It checks linked guest machine bytes and stock original hook words.
No real-game full-protocol PFIS/PFWE exchange, original-game worker
startup or multiplayer handshake has been demonstrated through it,
and it never allocates, writes hooks, resumes VMs or frees memory.

Independent disposable pairs 28062/28063 and 28064/28065 installed
the three additional original PFWE/worker integration words alongside
the PFIM baseline. Both pairs remained running with the host attached,
but long software-rendered intro/menu transitions prevented them
from reaching the original I.LINK Battle driver in the bounded windows.
No worker magic/readiness/heartbeat or PFIM traffic was observed in
these runs. This is **unexercised worker entry**, not a passed
callback-worker lifecycle or a demonstrated kernel crash. See
[negative worker-entry evidence](../../reports/gt3-stock-worker-entry-28062-28065.md).

**Remaining release blockers:** normal-original-game PFIS frame
exchange and PFWE event delivery on two simultaneous VMs; observed
native worker binding and termination; JIT coherent, reversible
14-site hooking with in-flight guest quiescence; safe same-session
native arena release or a deliberately lifetime-resident allocation;
validated menu reentry/disconnect recovery and a real linked race.
The host-side heap metadata split is experimental, *not* a native
\`memalign\` invocation or production-safe allocator. No GT3
production protocol is enabled.


## Original-game worker startup now live-qualified via first PFIM (2026-11-28)

A new disposable pair with the **old** native-bind interception
(28070/28071) reached Arcade Mode > I.LINK Battle and received
two real PFIM controls **per VM**, yet neither the worker magic,
ready field, heartbeat nor thread ID appeared during the bounded run.
The original driver initialization JAL at `0x00102AC8` was therefore
not a usable startup event in that observed menu path.

The new optional guest `late_worker_pfim.inc.S` instead launches the
existing EE native callback worker **on the first original-game PFIM
CallRpc**. It claims a STARTING state, uses the previously verified
native GT3 thread helper with the guest-owned 16 KiB stack, records the
thread ID, and restores all 8 original RPC register arguments,
guest stack and return address before tail-jumping to `rpc_call`.
The separate `late_worker_plan.py` machine-checks the linked ELF
prologue, helper call, return path and original caller ABI; the
test suite verifies independent native relocation bases and rejects
altered code. The original 11-hook PFIM-only bridge changes exactly
two observed PFIM call-site destinations. A strictly offline full
14-site manifest also accepts `worker_entry='late-pfim'`.

**Live stock PCSX2 EE recompiler test 28074/28075 PASSED:**
both independently running GT3 USA v1.10 consoles entered their
original i.LINK menu, sent and received two genuine PFIM controls
each, then reported a guest worker ready value **1**, valid magic
`0x504C4E4B`, thread ID **21** per emulator, and advancing
heartbeats (first **684/669**, end **0x4330/0x42E2**).
The callback workers remained alive through the controlled
220-second test, and all guest processes were disposed afterward.
The original `0x00102AC8` binding JAL and PFWE callback-address
words were **not modified** in this successful late-start trial.

This **fixes actual EE callback worker startup**, but no PFWE
event has yet been shown consumed by GT3, and no original-game PFIS
frames or two-player racing were exchanged. Native memory was
reclaimed by emulator disposal, **not** safe hot-free in a running
guest. See [verified worker-start evidence](../../reports/gt3-stock-late-worker-pfim-28070-28075.md).


## Original GT3 PFWE event callback delivery now live-qualified (2026-11-28)

The disposable dual stock PCSX2 2.9.129 EE-recompiler GT3 USA v1.10
test **28076/28077** reused the newly qualified first-real-PFIM
callback-worker startup, with its verified 32 KiB native-heap resident
allocation per guest. On each original-game instance, the guest
worker reported valid magic \`0x504C4E4B\`, ready 1, guest EE
thread ID 21 and advancing heartbeat.

The same **single owner of each PINE connection** published controlled
PFWE STATUS \`0xFFFFFFFF\` (76-byte virtual two-GUID topology) and
PFWE MESSAGE \`0xFFFFFFFC\` (12-byte peer control) into the resident
native-owned mailbox. The host wrote event state **last** and never
cleared it. **Both original GT3 EE workers consumed both event
types**, clearing their own event state. Immediately afterward the
game's **original native network state** at \`0x004AB238\`
showed \`node_count=2\` and at \`0x004AB23C\` \`node_mask=0x3\`
on BOTH consoles, not merely a host test marker.

The bounded PFWE run finished without a callback timeout and all
disposable processes were terminated. The native arenas were not
hot-freed inside a running PCSX2 guest. See the
[actual original-game PFWE evidence](../../reports/gt3-stock-two-console-pfwe-28076-28077.md).

This completes a significant **real-game PFWE injection/consumption
and topology notification** gate. The events were host-generated for
research, not yet sourced from actual peer PFIS data or hardware.
There is still no demonstrated **real original-game 124-byte PFIS send
plus 992-byte reply between peers**, linked synchronized racing,
safe in-game reentry/free or qualified general JIT invalidation.
GT3 must remain experimental.

## Live stock GT3 Compete/Compete qualification (2026-11-28)

Two original USA v1.10 games on stock PCSX2 2.9.129 reached Super Speedway with two independent drivers, both reporting PLAY/PLAY and no Broadcast node. The previous single-driver/spectator result was caused by role selection in the shared countdown: choose Compete on **both** consoles before confirming either. The live trace corroborates the native state announcements and separate car controls. At the retained checkpoint 5,046 genuine PFIS replies were published with zero failure, future or cancelled replies. See [the experiment and repeatable menu procedure](../../reports/gt3-stock-compete-compete-live.md). This qualifies a research gameplay path, not a complete race, public installer, hot release or reconnect. The production registry remains disabled.

## Repeated race and full menu reentry (2026-11-28)

The old one-key-per-generation policy stalled after the first menu reset. An opt-in one-second refresh of actual observed selector-zero key requests recovered the settings handshake and supported two consecutive Compete/Compete races in the same emulator processes. Native inputs ended each race, returned both games to course selection, then i.LINK settings and Arcade Mode; both reentered i.LINK without reinstalling. The final live checkpoint recorded 14,016 PFIS completions with zero failure/future/cancelled replies. See [the live evidence](../../reports/gt3-stock-race-reentry-live.md).

The new `managed_install.py` composes the audited late-worker build, paused native-heap reservation, fourteen-hook installation and resident process supervisor, with explicit disposable ownership. It is a candidate, not a qualified production launcher. No race finish/results, full installer live qualification or safe hot-free has yet been demonstrated. The protocol stays outside the production registry.
