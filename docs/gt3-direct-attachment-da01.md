# GT3 direct attachment — DA01 foundation

## Product direction

PiNE.LINK is a virtual communication hub, not an emulator supervisor. GT3
should eventually attach to independently booted stock PCSX2 instances using
the same automatic discovery and eight-slot connection model as other games.
The native game owns menus, configuration, saves and process lifecycle.
The Cabinet Manager remains optional provisioning and disposable test tooling
until the direct path is qualified. The branch incorporates merged Cobra PR #37 and reuses the common hub's
existing discovery, slot assignment, protocol arbitration and process evidence.
GT3-specific writes remain separate from the existing Cobra path.

## Initial implementation

From the repository root, on Linux with explicitly configured distinct local
Unix sockets:

    python -m research.gt3.direct_attachment /absolute/socket-a /absolute/socket-b

The probe accepts 1–8 endpoints, validates the existing USA 1.10 revision and
14 original-code anchors twice, pins each PINE connection, checks Unix peer
PID, process generation and socket inode continuity, and samples the existing
native watches. It distinguishes a stable prelink candidate from changing or
other observed native state. It accepts running or paused observations but
never authorizes installation, including when paused. It closes only its own
connections. It does not launch, terminate, pause or resume a VM, modify game
memory or touch persistent game files.

The standalone diagnostic requires currently available endpoints. The common
hub now also supports automatic repeated read-only observations:

    python pine_link.py --hub --gt3-direct-observe /absolute/socket-a /absolute/socket-b

The usual eight hub slots and configured unix-dir:PATH slots are reused.
Start the hub before or after the independently configured PCSX2 instances.
No second IPC client is opened by the observer: it briefly pins the existing
hub connection after exact profile selection and checks the current node token,
Unix socket identity and process generation before sampling. It releases the
pin on success or rejection. It reports changes in observed state and clears
stale observations when the node or protocol disappears. The hub's discovery
backoff handles absent endpoints; there is no retry inside a pinned observation.
The observer does not create gameplay sessions and never authorizes installation.
Only Linux local Unix sockets are eligible; numeric TCP slots cannot provide
this Linux peer evidence. The existing managed GT3 path is unchanged.
Metadata, PID and socket checks are continuity evidence, not proof of exclusive
storage or native execution quiescence. Stock PINE has no atomic snapshot,
compare-and-swap, continuous pause lease or guaranteed EE JIT invalidation.
Same-process reset detection is not proven by these checks. No Windows support
or new protocol activation.

## Why not remove disposable checks?

The current resident installer reserves 32 KiB by modifying paused allocator
metadata and installs 14 game hooks. ManagedGt3Installation, ResidentNode,
FullResidentHost and DisposableGt3Supervisor depend on process-lifetime
containment when a write or poll fails. Removing a flag would remove that
containment without replacing it. Retain existing behavior and protocol
registration until an independent direct lifecycle is qualified.

## Gates

- [x] Identify managed ownership dependencies and add independent read-only
  diagnostic and synthetic coverage.
- [ ] Execute focused and full regression suites; qualify real Linux stock
  running/paused observations and same-process reset detection.
- [x] Integrate opt-in read-only observation with ordinary eight-slot hub discovery,
  arbitration, pre-pin discovery retry and non-owning transport evidence.
  Integration tests added; execution and live qualification pending.
- [ ] Audit native menu/allocator boundary and choose a qualified installation
  mechanism; establish exclusive execution boundary and cache coherency.
  No guessed heap locations or rollback after guest execution.
- [ ] Establish guest-owned adapter lifecycle, bounded link-loss behavior,
  native failure semantics and explicit recovery without terminating external
  emulator processes. Consider resident-until-reset with dormant behavior;
  do not assume hot-free is required or already safe.
- [ ] Qualify opt-in writable direct attachment, two consoles, full races,
  menu reentry, host exit/restart, VM reset, failed transport and no unintended
  persistent file changes. Preserve current PFIM/PFIS/PFWE relay semantics.
- [ ] Qualify automatic topology transitions at native boundaries (including
  post-race), larger cohorts and Windows. Eight slots are not an eight-racer
  qualification.
- [ ] Enable ordinary automatic attachment only after these gates; deprecate
  mandatory managed launch, retain optional provisioning/test tooling.

## Verification status

14 standalone and 11 common-hub synthetic test cases are present. See the
2026-11-30 qualification below for successful local regression and live
read-only results. No writable direct attachment or release qualification is claimed.

## Next implementation gate

Audit native adapter installation separately from process ownership. The first
writable candidate must establish a safe guest execution boundary, qualified
allocation and instruction-cache coherency, and a failure contract that does not
terminate external emulators. Do not activate the protocol merely because all
slots report prelink-candidate. Retain the working managed relay as a test path
until a non-owning resident adapter has passed native gameplay and disconnect
qualification.


## Live Linux direct-observation qualification (2026-11-30)

Tested the user-supplied complete branch ZIP, head 5ae8f174116b67a4b9d8fb7d9a36d047415c6957. All seven changed files matched their Git blob hashes from PR #38. Focused synthetic tests: 25/25 passed. Full default unittest discovery: 960 discovered, 943 passed, 17 skipped, zero failures/errors. Git cloning remains unavailable (DNS); the ZIP removed the source-access blocker.

Recovered the original PCSX2 2.9.129 Linux AppImage and BIOS from the supplied TC3 archive and original GT3 USA v1.10 ISO from the seven supplied volumes. ISO SHA-256 matched 0946bb943a766d0afe057fbff5aa96132b16a797f3e3edc985a3b6d2f3afee0e. Used the extracted stock AppImage under Xvfb, two independent fresh profile/BIOS/runtime/home directories, separate Unix sockets, null renderer to reduce overhead, disabled compatibility patches and game fixes, and disabled memory-card slots. No Cabinet Manager or PiNE.LINK-managed launch was used. A separate local harness owned only its test processes. The initial setup attempt used the wrong data-directory nesting (the AppImage appended PCSX2); neither VM reached PINE and the test harness stopped them. Corrected the profile location for the successful attempt.

The exact committed CLI `python pine_link.py --hub --gt3-direct-observe` was started before either VM with two explicit unix-dir slots and a 0.3 s scan interval. Independently started the VMs one second apart. Both endpoints were detected with exact GT3 metadata and kernel process identities. Early original-code anchor mismatch was correctly rejected; both subsequently reported other-native-state and then prelink-candidate while running. No guest writes, hooks, or relay activation are present in this path. No independent wire capture was performed.

The hub stopped on SIGINT with exit 0. Both emulator processes remained alive. The exact standalone module then opened fresh connections to both sockets, exited 0, and reported both running prelink candidates: driver_pointer=9753904, node_count=0, node_mask=0, sequence=0, session_state=0, installation_allowed=false. Both native emulator logs independently recorded hub disconnect and later standalone connection/disconnect. The test harness separately terminated its own emulators, both exited 0; sockets disappeared. No cgroup OOM or OOM kill occurred. Hub log SHA-256 4d0e6826a3c4b051411f504660800b07bd9933f9f7d27ec20760f276aaf0fcfd; harness result log SHA-256 eab2fd1e217f298270eb7dc1aa3d5b2f537df1445aa0280c078e09a77d8866a8.

Scope: one successful two-VM running read-only trial, not rendered gameplay, not paused-state or same-process reset qualification, not installation safety or writable linking. The prelink predicate is an observation, not permission to install. GT3-DA02 remains gated on safe native allocation/execution/cache-coherency and an independent adapter lifecycle. Managed GT3 behavior and activation are unchanged.


## DA02: separate adapter planning from process ownership

Implementation commit 2550257e38393bac24678820ff53331a997bf2e4. Extracted the existing read-only planning/build functions into `research/gt3/adapter_preparation.py` and retained the existing managed installer interfaces as compatibility imports. Managed process disposal, staging, activation policy and relay behavior are unchanged.

A separate non-owning diagnostic can now evaluate an independently running GT3 instance which the user has paused at the original initialized prelink boundary:

    python pine_link.py --gt3-direct-prepare /absolute/pcsx2.sock

This uses the existing pinned read-only facade, checks the native prelink observation, prepares the candidate allocator geometry, builds the existing adapter with local clang/LLD, validates the original hook inventory and PFIM entry, and repeats the heap, hook and native-state checks. It returns a summary only; no prepared plan or live write authorization is returned. It never pauses, resumes, launches or stops the VM. Running VM, changing status, unsuitable native state, stale candidate and invalid original code must reject rather than relax the checks. A repeated paused observation still cannot establish a continuous pause lease or instruction-cache coherency. No guest allocation, executable installation or hook activation occurs.

Local verification on the user ZIP plus the five exact committed changed source/test blobs: six new tests passed; full unittest discovery 966 discovered, 949 passed, 17 skipped, zero errors/failures. Real cross-compiled adapter build exercised in synthetic and live read-only preparation. All five local Git blob hashes matched the committed tree.

### Live stock PCSX2 preflight (2026-11-30)

Used the previously recovered original USA 1.10 ISO and stock PCSX2 2.9.129 Linux, isolated test profile, null renderer, disabled memory cards and independently owned test harness. Three attempts:
- First reached running prelink, then X11 client authentication failed before pause; all processes exited normally.
- Second corrected X11 authentication but an audio-error modal prevented the configured pause hotkey from taking effect. The actual new CLI rejected the running VM (exit 2), and the emulator remained responsive.
- Third dismissed that modal, used the normal emulator pause hotkey from the external harness and observed PINE status 1. The exact new CLI returned exit 0, `prepared-observation`, 32768 candidate arena bytes, 1792 adapter code bytes, 14 verified original integration sites, `heap_revalidated=true`, `installation_allowed=false`. Adapter code SHA-256 a01b241e9753410f6587ea363ef5d2e0b55d837bdba40dcae5bc657a9963d559. The VM remained alive; external harness resumed via the normal hotkey (PINE status 0), then shut down normally (exit 0). Hub and Xvfb also exited 0. No OOM or OOM-kill count increase. Final harness log SHA-256 6da7d9a6e122d0e889a0dc3d2fd03f68fc1a726c563679e600845b28effd1513.

This is a single-console stock, user-pause-equivalent read-only adapter preparation proof, not writable direct attachment or gameplay. No production activation change. The diagnostic is explicit and requires local compiler tools; automatic preparation/installation has not been enabled. Next gate is a qualified exclusive execution/allocator boundary and cache-coherency mechanism, with a non-owning failure/recovery contract before attempting direct installation. In particular a snapshot of VM status 1 does not confer control of the pause state, and the GUI pause used by the independent test harness is not a production synchronization mechanism.


## DA02 continuation: staging transaction and execution-boundary audit

Implementation commits 452665106784ba12e4458e6c98d6a9ab8842550e and
3965d1491268942c5dc29f59371dca94fde22b37.

The existing managed multi-node installer and independently staged managed
ResidentNode now share one StagingTransaction. It contains no process
handles, process launching, termination, or recovery callback. The managed
callers still explicitly provide disposable containment and enforce their
existing ownership/pause guards; the shared operation records preflight,
reservation, code, mailbox, hooks and verification separately. It checks the
caller guard between write chunks, treats any attempted reservation as
potentially mutating, records the failure phase, refuses replay and never
speculatively rolls back. The journal is in-memory and not an atomic PINE
transaction, persistent recovery record, execution barrier or write
authorization. Managed failure disposal is unchanged. The direct diagnostic
now explicitly reports continuous_pause_proven=false and
cache_coherency_proven=false in addition to installation_allowed=false.

### Exact PCSX2 source audit

The supplied nested PCSX2 2.9.129 source ZIP (archive commit
091ab68708a555198d80a7216965481c7ddd0d98; SHA-256
623107a631e5d1b4571875146991e8bc91334164cdc2231fabf89e2b0548586a)
was inspected. In pcsx2/PINE.cpp, the PINE Server thread parses sequential
commands (ParseCommand, lines 511 onward). MsgWrite32 calls
vtlb_ramWrite directly (608–618), without a CPU-thread transaction or a
checked return value from vtlb_ramWrite. MsgStatus (726–745) maps the
current VM state to a small enum; it exposes no pause epoch or VM reset
generation. VMManager.cpp SetState (270–308) publishes its state before the
VU/GS waits on the pause path. In pcsx2/vtlb.cpp (344–353) the RAM write
is a memcpy into mapped RAM; there is no explicit code-cache synchronization
in this routine. Existing implicit recompiler mechanisms are not ruled out,
but PINE does not attest that they completed for this write. The stock
command list exposes no atomic guarded batch or exclusive pause lease.
Neither PINE transport pinning nor matching paused snapshots can replace an
execution barrier. Do not assume a positive write acknowledgement establishes
all mapped writes or execution coherency.

### Live paused-running-paused observation

Stock Linux PCSX2 2.9.129, GT3 USA 1.10, one independently started isolated
test VM, null renderer, no memory cards. The exact direct observer reached
prelink, then the separate harness stopped the hub and paused the game using
normal UI input. The first attempt failed before the pause because the
X11 authority file was absent; all test processes exited normally. After
fixing the harness Xauthority environment, baseline direct preparation
succeeded. During a second invocation of prepare_observed, a test-only
builder wrapper built the same adapter and toggled the real VM to running
and back to paused before returning. Raw metadata on the same pinned PINE
connection independently recorded status 0 and then 1. The actual unchanged
preparation checks subsequently returned the same prepared-observation
(32 KiB candidate, 1792 code bytes, 14 hooks, same code SHA-256
a01b241e9753410f6587ea363ef5d2e0b55d837bdba40dcae5bc657a9963d559).
This is a demonstrated missed intervening execution state, not a speculative
race: the report still correctly prohibited installation. No guest memory
writes were performed. The VM remained alive, resumed normally and exited
0; hub and Xvfb exited 0. Log SHA-256
c2ad3084bf7aeaeea36321d889b8e0dc6a01c8b226882974518b3bce96a63f16.

### Live shared staging regression

A separate fresh owned stock test VM was observed and manually paused via
the external harness, with no Cabinet Manager launch. The actual modified
ResidentNode.prepare().stage() returned staged and the shared transaction
reported VERIFIED, failed_stage=None, writes_possible=true. The independent
verify_staged() check passed; PINE still reported paused and the process
was alive. The test deliberately did not resume the installed guest,
exercise multiplayer or attempt a non-owning write. Existing owned
disposal was exercised: graceful termination timed out while paused, then
the existing kill fallback ended the owned test process (exit -9); hub
and Xvfb exited 0. No new OOM or OOM-kill event in either live trial.
This is a staging/readback regression, not graceful removal, execution or
independent installer qualification. Log SHA-256
9cc745814c225aef5f8d3f9d94d08e9ee974a50f99dca2a07bd6a5d6c1b599c9.

### Regression and next gate

Exact locally tested source blobs for the six changed files match the two
committed trees. Nine new staging fault-injection tests and one new
pause-cycle limitation regression pass. Focused direct-preparation plus
staging tests: 16/16. Full discovery: 976 discovered, 959 passed, 17 skipped,
zero failures/errors. No new direct write route or protocol activation.

The next technical choice is a supported execution boundary, not another
process manager: investigate whether a native guest lifecycle mechanism can
establish allocator ownership and a coherent activation boundary without
unowned executable storage; if stock PINE alone cannot support it, evaluate
a narrowly scoped emulator-provided transaction interface separately. Such
an interface would need to serialize against VM execution/reset, verify
memory preconditions and acknowledge cache synchronization before activation,
with bounded failure recovery. A paused-status polling loop is insufficient,
as demonstrated above. Do not enable independent staging until the chosen
mechanism is implemented and qualified. No requirement for a custom emulator
has been adopted at this point.


## DA02 continuation: native SIF registration boundary

Implementation commit 7ecf590ea7eaa2b0918d84224d2706e41f150c32. Added
`research/gt3/native_boundary.py` and integrated its observations into the
existing `--gt3-direct-prepare` report. The standalone read-only diagnostic:

    python -m research.gt3.native_boundary /absolute/pcsx2.sock

uses the existing original revision checks, pinned local Unix endpoint
and two fixed-address context samples bracketed by native-state checks.
It does not follow guest-provided pointers or expose a write operation.
Changing samples are not accepted as stable registration evidence. The
preflight now also rejects inconsistent SIF samples; a stable sample never
authorizes installation. Nonzero packet/queue markers are only observed
activity indicators, not a definitive classification of all in-flight work;
absence of markers is not proof of quiescence.

### Source interpretation and consequence

Reviewed the reference 1.00 decompilation:
- [pdi1394_rpc.c](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/engine/pdi/pdi1394_rpc.c)
  and [internal context layout](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/engine/pdi/pdi1394_rpc_internal.h).
- [SIF RPC implementation](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/sdk/libkernl/sifrpc.c)
  and [structures](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/include/sif.h).

The native driver starts a PFWE server thread before binding PFIM/PFIS.
The registration operation stores its handler in the actual server
descriptor, not just in the registration instructions. Native synchronous
RPC also waits on a semaphore which is signalled by its completion handler;
PFWE processing updates queues under a lock and wakes waiting threads.
Consequently, copying payload buffers alone is not a demonstrated
replacement for native completion/callback semantics. The 1.10 fields
below corroborate the reference layout but do not independently establish
all 1.10 function semantics or rule out every possible data-only design.

The existing full_driver_plan.py changes two instructions used during
native PFWE registration and the earlier worker binding call. A late
PFIM worker entry already accommodates the latter having run. The prior
prelink predicate alone did not establish whether PFWE registration had
already happened. Patching its earlier registration instructions at that
boundary does not prove the existing registered descriptor has been
replaced. This is a newly documented direct-activation gate, not a claim
that previous managed gameplay failed or that physical PFWE events were
actually observed after an adapter was installed.

### Live evidence

Two separate fresh stock PCSX2 2.9.129 Linux processes, original USA
1.10 ISO, independent test profiles, null renderer, no memory cards,
external harness and common read-only hub. The hub was stopped before
each standalone test. In both instances the exact new boundary observer
reported native-sif-registered-and-bound during running, native UI pause,
and native UI resume. All six samples were prelink-candidate with matching
double reads, original PFWE handler registered in the native descriptor,
both RPC clients bound, no sampled packet/queue activity markers, and
installation_allowed=false. The original callback address, server
identifier, receive buffer, registered server link and queue backlink
matched the reference context layout. Both VMs remained alive and exited
normally (0/0), with hub/Xvfb cleanup also exit 0 and no new OOM events.

The second run also exercised the exact updated CLI while paused:
exit 0, prepared-observation, 32768 candidate arena bytes, 1792 code
bytes, 14 hook sites, heap_revalidated=true, native_clients_bound=true,
original_pfwe_registered=true, continuous_pause_proven=false,
cache_coherency_proven=false, installation_allowed=false. Normal native
resume and shutdown followed. No guest writes or executable hooks were
performed by either test. Log SHA-256:
- First: 8dd7a9a8f2984f8e32487067aecc476e4ace0f54e28c26e4ca36d2474506fb76.
- Second: 5b9db37168d0604e111a8be756896b334b7baccd09ce46b33436787285e89847.

Nine additional synthetic tests passed; full suite 985 discovered,
968 passed, 17 skipped, zero failures/errors. Focused native-boundary
and direct-preflight suite 16/16. All four changed local source/test
blob hashes match the implementation commit. No managed installer,
relay or activation changes.

### Remaining gate

Direct activation requires a qualified execution boundary and a
verified strategy for already-registered PFWE server ownership, including
no outstanding native callbacks and no double delivery when the resident
worker is active. A native menu/readiness observation is not that boundary.
Investigate native registration/dispatch semantics and cache coherency
under controlled research before proposing a writable route. If a supported
stock interface cannot supply the necessary guarantees, evaluate a scoped
emulator-side integration as a separate design decision; do not make a
custom build mandatory without evidence. Non-owning failure recovery and
live independent installation remain unqualified.


## DA02 continuation: audit actual PFWE handler after staging

Implementation commit b840373c69de981d3f1808979202ae7cb6f861f4.
The new research-only `pfwe_ownership.inspect_staged(node)` audits a
fresh paused, already-staged ResidentNode. It repeats existing staged
verification around two native descriptor/worker samples, reconstructs
the existing audited integration manifest, checks the linked suppression
routine's actual return/zero instructions, and distinguishes original,
suppression, unexpected, unverified or changing registration. No native
pointer obtained from the guest is followed. It is not a runtime
publication guard and does not modify the existing managed relay.
Even an observed suppression handler is not proof that earlier native
callbacks have drained. Publication authorization remains false.

### Live counterexample

Stock PCSX2 2.9.129 Linux, original USA 1.10, fresh isolated profile,
null renderer, memory cards disabled, external disposable research harness
and normal UI pause. Used the existing ResidentNode.prepare().stage()
path, not a non-owning installer. Before staging, native PFWE handler
was 0x0026e5c0. Existing staging transaction reported VERIFIED, and
verify_staged() passed. The new exact diagnostic then reported
original-handler-registered, consistent=true, registered_handler=2549184
(0x0026e5c0), worker_not_started=true, activity_observed=false,
suppression_observed=false, exclusive_delivery_proven=false,
publication_allowed=false. Thus staged registration-site instructions
did not replace the already-registered original descriptor. The native
worker was not started, and neither physical PFWE delivery nor duplicate
delivery was observed. No claim is made about later game execution or
actual previous managed session failures.

The VM was still paused and alive after inspection. No new guest writes
were introduced by the diagnostic; the existing disposable staging
operation did perform writes. The test deliberately did not resume the
staged guest. Existing owned disposal needed its kill fallback (exit -9);
hub/Xvfb exited 0; no new cgroup OOM event or OOM kill. Harness exit 0.
Live log SHA-256 6f2cbca3f317e0963d29f3266c82c8a4f20f418260ab970dd37f1608e3d87ef8.

Nine additional synthetic tests passed (including real offline adapter
build), full local suite 994 discovered, 977 passed, 17 skipped,
zero failures/errors. Both new source/test Git blob hashes match the
implementation commit. The live trial and local regression used the
retained workspace; no fresh full-tree Git checkout was made.

Next: establish a supported synchronized handoff of callback ownership,
including outstanding native work, and qualify actual native dispatch
under controlled conditions before enabling writable direct attachment.
The present audit identifies the mismatch; it does not resolve it or
change the callback descriptor. No production activation, executable
adapter change or custom-emulator dependency was introduced.


## DA02 continuation: guest-synchronized PFWE handoff

Implementation commit 1c4f1f242b7375d6832ea9492eb52fcac0650351.
The previous ownership audit showed that late staging leaves the already
registered PFWE handler unchanged. This continuation adds a separate
experimental guest build and an offline handoff reference model. The
normal adapter build and managed runtime selection remain unchanged.

### Exact revision audit and candidate

The original user-supplied USA 1.10 CORE.GT3 was extracted locally and
its recorded SHA-256 and embedded payload signature checked. Disassembly
of the exact original executable confirmed the queue-pop routine sets
active before dispatch and clears it on an empty poll, the server
dispatch reads the registered handler, and the native server loop
calls dispatch before polling again. The same native interrupt-exclusion
helpers surround queue-pop operations. The original disable helper
returns the prior enable state; the enable helper must not be called
when the prior state was disabled. Five original function ranges are
fingerprinted for the candidate's read-only primitive audit.

The optional candidate worker uses a guest-side interrupt-excluded
critical section to check the registered PFWE descriptor, native
client/queue state, and empty/inactive queue before changing the
registered handler to the existing suppression routine. Busy work
defers the attempt, with a bounded retry/yield policy outside the
critical section. The worker publishes a separate guest handoff result
and cannot advertise readiness or begin its callback pump before a
successful transfer. Invalid state or retry exhaustion poisons readiness
instead. No automatic rollback, detach, or restoration is claimed.
This is guest-local synchronization, NOT an exclusive host/VM execution
barrier for loading the adapter, and not proof against competing host
writes, resets, savestate loads, cached executable instructions, or
physical traffic arriving later.

The reference model exercises native dispatch, pending-work deferral,
handoff, worker readiness, one-slot publication, stale IDs/generations,
drain and fault. Its transitions are atomic by construction and its
generation/receipt semantics are model-only; they are not evidence that
the existing guest or host implements the entire lifecycle. Bounded
exploration to 11 steps with at most two native and two resident events
visited 346 states and accepted 985 transitions without violating the
checked invariants.

### Local regression and live experiment

Six changed source/test blob hashes match the committed tree. Sixteen
new tests passed; full local regression discovered 1010, passed 993,
skipped 17, zero failures/errors. Candidate builds at two relocated
addresses were deterministic, passed the existing fourteen-site
integration and PFIM audits, and checked the worker entry and native
critical-section call/store ordering. The default late adapter retained
its 1792-byte build fingerprint at the test relocation.

Three separate owned disposable stock PCSX2 2.9.129 Linux GT3 USA 1.10
trials used software rendering, fresh isolated profiles and disabled
memory cards. Each passed both native primitive hash samples, staged
the 2384-byte candidate using the existing ResidentNode safeguards, and
confirmed the original handler was still registered before resume.
The first trial timed out during menu navigation. The second selected
Single Race due to wrong PCSX2 directional binding names and was
stopped. Correcting the bindings in the third trial allowed ordinary
controller input to enter Arcade Mode and i.LINK Battle.

On the third trial the genuine native menu transition to ar/connect
triggered the resident worker. The registered handler changed from
the original 0x0026e5c0 to the exact relocated suppression routine
0x00afc788. The guest's handoff result was 1, readiness was 1,
heartbeat was 7 and worker thread ID was 21, with PINE status running.
No host callback was published; the experiment observed activation
and the registration handoff, not actual physical callback suppression
or two-console delivery. The owned test emulator required the existing
forced-stop fallback (exit -9); hub/Xvfb exited 0, and cgroup OOM
and OOM-kill counters remained zero. All test processes were cleaned up.
No direct writable installation or ordinary user-VM shutdown was
qualified.

Harness log SHA-256: first
2d90d6a5eb4fd93feb577637eab86072c68127c7024d424e5191ee9d40f415d9;
second c99347f9014d36e9a28307cf3f4202f716410f838fb60a300ea1ed0657e385d9;
third f93f56bf960472b8cb1dc1d0783e310afa9f3c9dfd41af9b76bc7bed3c7a8f37.
No proprietary binaries or game media are included.

### Remaining gate

Qualify real callback delivery with both peers and separate physical
and virtual dispatch observations; test active native work deferral,
bounded failure, generation/reset invalidation, and ownership loss.
The experimental build must not be selected automatically. Real
non-owning loading/executable-cache synchronization and recovery remain
unqualified. No custom emulator dependency or production activation
change has been introduced.


## DA02 continuation: runtime ownership and callback retirement model

Added `research/gt3/pfwe_runtime_gate.py`, an offline-only evidence model
for the separate experimental PFWE handoff candidate. Requires a nonzero
allocation-generation token, stable worker identity and handler ownership,
completed handoff and advancing heartbeat before reporting observed
readiness. Paused or unchanged heartbeats are not counted as ready. Lost
generation, replaced thread, regressed handoff/heartbeat, unexpected
mailbox state and stop/fault are fail-closed and sticky. An explicitly
observed occupied callback slot may later be recorded as retired, but
retirement is not proof of native handler effects or exclusive delivery.
Unobserved publications cannot be counted, and stale event identifiers
cannot be replayed in the model. Pending retirement evidence is preserved
on fault.

No live relay path imports this module. It cannot publish callbacks,
install code or authorize writes. The current experimental guest does not
establish a nonzero allocation-generation marker; the model assumes a
future qualified provider rather than manufacturing one. Matching sampled
values also cannot prove continuous execution ownership or same-process
reset exclusion. Actual callback consumption/native effects and physical
versus virtual duplicate-delivery qualification remain pending.

Verification: 13/13 new focused tests passed, full retained local checkout
1023 discovered, 1006 passed, 17 skipped, zero failures/errors. Exact new
source/test blobs checked against local hashes. The previously recorded
stock handoff experiment remains valid; no new live emulator run or
callback publication was undertaken in this continuation. Existing managed
relay, guest build and protocol activation unchanged.


## DA02 stock PCSX2: native PFWE STATUS consumption

2026-11-30. Retained workspace and reorganized uploaded sources were available.
Verified nine relevant local Git blob hashes against PR head 4c2f5b1
(handoff builder, handoff assembly, native adapter, runtime gate,
ResidentNode, PFWE ownership diagnostic, full host, mailbox host and RpcBus).
The 13 existing focused runtime-gate tests passed again. No source changes
or fresh full regression run in this continuation.

A fresh independently launched stock Linux PCSX2 2.9.129 test process
used original GT3 USA 1.10, separate scratch profile, disabled memory
cards, software rendering as shown by the emulator UI, and the existing
disposable staging safeguards. First attempt reached prelink but failed
in external X11 authentication before pause/staging; all three processes
exited 0. Retried with corrected Xauthority environment. Second attempt
verified the native synchronization primitive hashes, staged the existing
2384-byte experimental handoff build, observed original PFWE registration
before resume, then entered native i.LINK Battle through normal UI input.
The resident worker took over registration (handoff=1, ready=1, thread
21, heartbeat=10). No Cabinet Manager was used to launch the test VM.

A bounded test-only harness sent exactly one existing RpcBus STATUS
callback (76-byte synthetic two-member topology payload, not a second
live console) using the existing mailbox writer in the already-staged
owned test VM. Before publication the native status block was zero and
the callback slot idle. The host observed the occupied slot, followed
by retirement and an exact byte-for-byte native status block match to
the published payload (node count 2, node mask 3). Worker heartbeat
advanced to 14 with unchanged handler/handoff/readiness/thread; a further
sample showed heartbeat 92, idle mailbox and the same exact native
status block. No retry or second callback was sent. This provides live
evidence of native STATUS handler effects via the experimental worker,
not only publication or retirement. It is not a full PFWE selector
qualification, physical/virtual duplicate-delivery proof, or multiplayer
test. The allocation-generation marker remained zero throughout; the
offline RuntimeGate therefore remains unqualified for live use. No
independent writable installation or live automatic publication was
enabled.

Existing owned disposal required kill fallback (-9); hub and Xvfb
exited 0, and cgroup OOM and OOM-kill counters remained zero. No external
user VM terminated. No code changes or new production activation.
First attempt log SHA-256:
25e099a5563ffdb1d159a0eb57060cdb67efbe9b44abdb903a3912bb128a1bb9.
Second attempt log SHA-256:
91ce8a0ffa3450cfe5147c63a9a39f7171746c1e5af60c01ac2200b2a0fe3c47.
Second harness SHA-256:
b8c24820eb183313ec3e69748e3d6d25e991cf0040a7c31f99b7b4c1caf337e9.

Next: establish a qualified allocation-generation marker and guest-owned
callback identity/acknowledgement, qualify duplicate-delivery exclusion and
non-owning failure recovery, and separately solve safe loading and cache
coherency. Do not infer exactly-once execution from a single successful
idempotent status update.


## DA02 stock generation/STATUS acknowledgement trial completed

The previously pending live acknowledgement and replay experiment succeeded on
stock PCSX2 2.9.129 with the experimental opt-in 2,736-byte handoff variant.
Two different 76-byte STATUS callbacks were independently acknowledged after
their native handler effects, with returned IDs 1 and 2 and matching nonzero
generation 3200796699. Reusing sequence 2 with a different third payload
caused guest fault 4, left the prior returned ID unchanged, and did not
alter the native status block. All observations were made on one owned,
disposable test VM; the second console's topology was synthetic. No OOM.
The existing owned cleanup required forced exit -9. The full retained
suite passed 1,018/1,035, with 17 skips and zero errors/failures.
No source change or automatic writable path was made.

Full reproducibility, hashes, counterexample limits and remaining
qualification gates: [GT3 DA02 live acknowledgement report](
../reports/gt3-da02-ack-live-20261130.md).

The narrow STATUS acknowledgement/replay target is now live-qualified
for this experimental configuration. DA02 as a whole is not complete:
a build-time generation label is not a trusted reset epoch, and independent
installation/cache coherence, non-owning cleanup and reattachment are
still unqualified. Keep this branch experimental and draft.


## DA02 continuation: non-owning resident reobservation (2026-11-30)

The research branch adds `DirectResidentLease`, a **read-only,
fail-closed monitor** for an already-staged experimental worker. It checks
pinned local PINE identity, handler registration, generation, worker
thread/readiness, advancing heartbeat, fault and acknowledgement
monotonicity. Stale, replaced or disconnected observed resident
generations are rejected without replay, VM termination or rollback.
The optional CLI monitors existing stock-emulator evidence but never
grants write permission.

**Actual stock Linux PCSX2 2.9.129 live test:** independently launched
GT3 USA 1.10 reached i.LINK Battle after the existing disposable staging
research path. The first pinned connection observed heartbeat 10 -> 303.
It was closed without stopping PCSX2. A new pinned client observed the
same native worker/handler/generation with heartbeat 303 -> 596; the old
monitor rejected use after connection closure, while a third fresh client
could still discover the running original game. No OOM. The separately
owned test emulator was subsequently terminated by the old disposal
fallback. No writable reattachment or reset recovery was performed.

14 new unit tests; the exact tested source/test blobs match GitHub commit
`30deaf7`. Full retained unittest suite: 1,049 discovered, 1,032 passed,
17 skipped, zero failures/errors. Details and reproduction caveats:
[GT3 DA02 resident reobservation](
../reports/gt3-da02-direct-resident-reobserve-20261130.md).

This closes **read-only reobservation following IPC disconnection**,
not independent installation or safe restoration of an old virtual bus.
Stock PINE does not attest a continuous VM reset epoch, execution lock
or JIT coherency. DA02 stays incomplete and this PR stays draft.


## DA02 stock installation/lifecycle boundary (2026-11-30)

**Live verified:** a stock PCSX2 VM reset preserves the independent emulator
process and Unix PINE socket but erases the staged native adapter and its
generation/worker markers. Previous `ResidentNode._check()` mistakenly
accepted the stale process/socket after reset. Commit `939b1b2` now
checks staged resident code and all fourteen hook sites; the corrected
guard was subsequently confirmed to reject stale resident evidence on
a separate actual stock emulator reset. Both emulator trials shut down
normally (0), with no OOM.

**Alternative supported stock mechanism investigated live:** PCSX2's
per-game `.pnach` loader applies/reloads an inert EE memory marker
through its emulator CPU-thread patch machinery, with no PINE writes and
no Cabinet Manager ownership. F9 reload changed the running marker from
`0x13579BDF` to `0x2468ACE0`; new PINE connections observed it without
terminating the VM. A separate F8 reset reloaded the patch, as independently
confirmed by PCSX2's ELF and recompiler-reset logs. Deleting the patch
file and pressing F9 **did not restore the old RAM**; an explicit restore
patch set the inert marker to zero, without terminating PCSX2.

**Still not qualified:** the attempted already-executed worker JIT
instruction experiment stopped before code modification because of an
initial signature mismatch and later game-menu navigation failure.
There is no live hot-code coherency result. The patch-loader success
tests **data writes**, not atomic 2736-byte executable staging, allocation
ownership or a trustworthy reset epoch. Safe non-owning code removal,
rejoin of outstanding RPCs, and two live GT3 consoles remain pending.

Full stock source audit, experiment hashes, reproduced results and
gate decisions:
[GT3 DA02 stock installation/reset/patch report](
../reports/gt3-da02-stock-boundary-reset-pnach-20261130.md).

PR #38 must remain draft. Preserve the previously verified PFWE STATUS
acknowledgement/replay implementation; do not enable independent writes
before execution/coherency and non-owning recovery are demonstrated.


## DA02 live execution/cache and supported native patch alternative (2026-11-30)

Source and stock-emulator experiments found no authenticated atomic pause or
reset epoch in the original PINE interface. A real F8 VM reset erased staged
native code while retaining PCSX2 PID and PINE socket inode. The committed
reset-aware `ResidentNode` guard rejected the observed stale adapter; the
original process continued until the disposable research harness cleaned it up.

Two narrowly scoped, controlled live EE-execution experiments now passed on
stock Linux PCSX2 2.9.129 / original GT3 USA 1.10, with the existing PFWE
STATUS-ACK candidate:

1. After the resident worker had already executed in native i.LINK Battle,
   paused stock PINE changed one instruction from increment-by-one to
   increment-by-two. The resumed worker's observed heartbeat parity followed
   the changed instruction, and native STATUS acknowledgement still worked.
   This does not prove a general cache-coherence or exclusive-pause contract.
2. A separate stock VM used the supported **per-game `.pnach` + F9 Reload
   Patches** mechanism instead of PINE code writes for the same *already
   executing* instruction. Native reloader changed +1 to +2, confirmed in
   RAM and all 24 subsequent heartbeat parity samples, then **explicitly**
   restored +1 using a second F9 reload, confirmed by 36 samples containing
   both parities. The patch file was removed after explicit restoration.
   Native PFWE STATUS callback again returned a matching generation-bound
   acknowledgement; native reset then erased the worker and the guard
   rejected it even though process/socket were unchanged. The emulator,
   hub and Xvfb exited 0, with no OOM.

This is live evidence for a **supported stock-emulator code-patch execution
path**, not a full independent adapter installation. Initial 32 KiB
allocation, guest-owned quiescence, atomic hook activation, reset
authentication, writable reconnection and real two-console GT3 remain
unqualified. The live tests still started with the existing **disposable
research installer** and never enabled an automatic writable path.

[Exact stock F9 executable patch and restore report](
../reports/gt3-da02-pnach-hot-executable-live-20261130.md).
Next experiment: opt-in small guest bootstrap applied by PCSX2's native
game-start patch loader, followed by guest-owned allocation/generation
and resident activation. Keep PR #38 draft and preserve the working
managed and PFWE callback paths.


## DA02 breakthrough: entire adapter staged through stock PCSX2 patches

A controlled **independently launched disposable** PCSX2 2.9.129 GT3 USA 1.10
test successfully installed the unchanged 2,736-byte experimental
native PFWE/STATUS-ACK adapter using **only the emulator's built-in F9
per-game patch loader for installation**: 695 first-phase native
heap/code words, then 14 original hook words, with exact readbacks
between phases and after disabling both temporary patch files.
The test deliberately made PINE guest writes raise exceptions during
installation.

The real game subsequently entered i.LINK Battle, registered the
resident PFWE handler, started thread 21, and advanced its heartbeat
33 -> 111. A separately published test STATUS callback produced a
valid generation-bound guest acknowledgement and exact native 76-byte
status. **That post-install callback publication used PINE writes**;
installation did not. After both patch files were removed, a new read-only
PINE IPC client reobserved the same running handler/generation with
heartbeat 235, and PCSX2 remained alive after disconnections. All
disposable test processes then exited 0, no OOM.

Reproduction and source execution-context audit:
[Stock two-phase native install](../reports/gt3-da02-pnach-two-phase-native-install-20261130.md).

This materially improves the stock-emulator viability of DA02, but the
patch-loader writes are **not an authenticated atomic installer**.
The loader reapplies patch=1 commands at VSync until removed; neither
the game native heap allocation nor 14-hook activation has a reliable
guest-owned commit/rollback transaction, reset generation or crash
recovery. Therefore **do not expose non-owned automatic writable
attachment**. Next live priority: same-process F8 reset, fresh
generation/restaging, then independent lifecycle and two-real-VM
qualification. PR #38 remains draft.


## DA02 live reset-and-restage qualification, stock PCSX2

A further **single-process, two-generation** live experiment reset the
guest through native F8 after its first generation-bound STATUS ACK,
without terminating or relaunching the independently launched stock
PCSX2. The original adapter vanished although process PID **19280**
and PINE socket inode **1317528** remained stable. A fresh PINE client
waited for the original GT3 complete native prelink state before
performing a **new read-only native heap preflight**.

The first adapter occupied **0x00AFC440**, generation **4230482382**.
The reset game selected a **different** heap address **0x0098EF00** and
new generation **929183406**. Its second native adapter was installed
through the same **two stock F9 patch-loader phases**, with **no PINE
guest writes during either installation**, and executed the original
game's native i.LINK Battle PFWE worker. The second valid STATUS event
produced the expected ACK ID **1** and exact native 76-byte status.
A deliberately **old-generation** callback using sequence 2 was
rejected with guest fault **4**, preserved the last acknowledged ID,
and did not alter native status. The emulator stayed running across
all observer disconnections. All three disposable research processes
ultimately exited 0; no OOM.

[Full live same-process reset/restage/replay evidence](
../reports/gt3-da02-same-process-reset-restage-20261130.md).

This now demonstrates **explicit recovery after a known guest VM reset in
the same unmodified emulator process**. It still does **not** establish
a reliable authenticated reset epoch, atomic native allocation/hooks,
safe rollback on partial failure, restoration of arbitrary in-flight
PFIM/PFIS traffic, or safe unattended production attachment to a
non-owned emulator. PR #38 remains **draft**.


## DA02: same-process F8 reset and stock native restaging

Live stock PCSX2 2.9.129 GT3 USA 1.10 experiment: a scratch/disposable independent emulator completed one original native PFWE generation, handled a verified STATUS callback, then F8-reset the guest **without replacing the PCSX2 PID or PINE socket**. The adapter disappeared. After closing and reopening the local PINE connection, the host **waited for the complete original driver pre-link tuple** before doing a fresh strict native heap preflight. Two F9 `.pnach` phases reinstalled a newly built 2,736-byte adapter at a *different* game heap base, again without PINE installation writes. The second native worker handled a fresh-generation STATUS event; a deliberately injected callback with the obsolete first-generation token faulted 4 without changing the native status. The final PINE client closed while PCSX2 remained alive; owned disposable cleanup then exited all test processes 0.

Exact live evidence: [same-process two-generation reset/restage report](../reports/gt3-da02-pnach-same-process-reset-restage-20261130.md), plus portable script/PCSX2 logs archived separately. This qualifies the **observable reset-and-restage path on one owned research VM**, not safe unattended installation into a non-owned VM. Stock PCSX2 F9 uses its emulation-thread patch/VSync path, but PINE-to-F9 preflight is not atomic; partial allocation/activation, IOP-side concurrency, save-state epochs and pending traffic recovery are still unresolved. DA02 remains experimental and PR #38 stays draft.


## DA02: stock emulator CPU-thread preconditioned staging (2026-11-30)

Two additional **live** disposable stock PCSX2 2.9.129 / GT3 USA 1.10 experiments exercised supported F9 native `.pnach` VSync operations: one with a last-written code sentinel preventing repeated VSync writes; a stronger one with **43 original 32-bit state preconditions**, **87 EXTENDED halfword tests per chunk**, and **695 image/heap words** across **five** bounded conditional groups. The stronger candidate loaded **1,130** patch commands and verified the exact 2,736-byte code and native heap changes, then enabled the unchanged **14** GT3 hooks separately, disabling both patch files after confirmation. The original i.LINK game initialized the native worker (handoff=ready=1, heartbeat 33 -> 111), consumed a STATUS callback with matching generation-bound ACK and exact native 76-byte effects, and survived PINE client disconnect/reconnect. Both owned trial processes and tools exited 0.

The exact locally tested guard renderer and four focused regressions are committed at **603bf426** under `research/gt3/pnach_vsync_stage.py` and `tests/test_gt3_pnach_vsync_stage.py`. They only generate candidate patch text; they do **not** write emulator files, launch/stop VMs, authorize installation or publish callbacks. Full original live scripts, emulator logs and limitations: [CPU-thread guarded staging report](../reports/gt3-da02-pnach-vsync-guard-live-20261130.md).

**Do not ignore the separate counterexample:** an earlier raw F9 two-phase test showed all memory and hook readbacks matching, but PCSX2 logged EE TLB faults and GT3 never started its native worker (see [hotpatch counterexample](../reports/gt3-da02-live-hotpatch-counterexample-20261130.md)). Even the new on-CPU-thread checks and one-shot sentinel are not a complete guest heap quiescence/rollback guarantee. Keep PR #38 draft, no production non-owning automatic writes.


## DA02 continued: stock native guarded staging and activation (2026-11-30)

A reproducible live stock-PCSX2 **unguarded** F9 installation counterexample
read back all 695 staged words and all 14 hooks, but GT3 stalled before the
worker started; PCSX2 recorded 50 EE TLB misses. Readback alone is **not**
a reliable installation admission criterion. Details:
[stock hotpatch counterexample](../reports/gt3-da02-live-hotpatch-counterexample-20261130.md).

The research guard candidate uses PCSX2's built-in EE VSync conditional
extended patch commands to check original code, allocator metadata,
unlinked i.LINK watches and a one-shot code sentinel **on the EE CPU
thread**. **Live negative tests** showed an intentionally mismatched
staging sentinel prevented all 695 stage writes, and a later intentionally
mismatched native image prevented all 14 original hook replacements.
The test restored each inert sentinel through stock F9 before retrying.

A **live positive test** then staged the full 2,736-byte experimental
adapter and activated 14 guarded hooks without PINE guest installation
writes. GT3's actual i.LINK Battle registered the adapter (handoff=1,
ready=1, native thread 24), its heartbeat advanced 33 to 111, and a
post-install native STATUS returned ACK ID 1, correct generation
409904306, fault 0 and exact 76-byte GT3 status effects. A fresh PINE
client reobserved the same resident after disconnection; PCSX2 continued
running. The owned disposable harness cleaned up emulator/hub/Xvfb
with exits 0/0/0. Evidence archive SHA-256
`f258e69113820411b401e4cad9808c2cfb165ba078e3acb1f489324935ac27c0`.

[Full guarded stage/hook live report](
../reports/gt3-da02-native-guarded-pnach-live-20261130.md).

**Still not qualified:** guest allocator ownership across external
preflight and multi-VSync staging, atomic lifecycle commit and rollback,
trusted VM reset/save-state epoch, safe non-owning partial-failure
recovery, in-flight callback reconciliation or two physical GT3 peers.
The PFWE/ACK/replay baseline and managed implementation remain unchanged.
Keep PR #38 draft; guarded stock patching is still opt-in research.


## DA02: PINE-native payload staging demonstrated (2026-11-30)

Controlled **stock PCSX2 2.9.129** live run: PINE transferred the complete
**2,736-byte** experimental GT3 PFWE/STATUS-ACK executable payload to unused
guest memory with VM paused, exact chunk/full readback, **no heap metadata
or hook changes** during transfer. After resume, **native CPU-thread F9**
guarded patches applied **only 11 heap edits and 14 hooks** in two passes,
with 176 halfword preconditions per pass; both sets were verified and the
patches disabled. GT3 reached real i.LINK Battle; PFWE guest handler handoff,
readiness and heartbeat **33 → 111** passed. Native STATUS callback ACK
**ID 1**, correct generation and exact **76-byte** GT3 status side effects
passed. An independent PINE observer reconnected while the same PCSX2
emulator and resident remained running; owned trial processes subsequently
exited 0. No mandatory Cabinet Manager, no production protocol edits.

This is the **first controlled PINE-payload + stock emulator-activation**
integration demonstration. It does **not** qualify independent automatic
native installation: the guest lacked an exclusive pause/IOP-heap lease,
the 11+14 patch edits were not a single transaction, and partial failure,
hot-free, trusted reset epoch, JIT invalidation for arbitrary PINE hot-code
writes, and two physical peers remain unresolved. **No production writable
direct attachment was enabled.**

See [PINE payload live native activation report](
../reports/gt3-da02-pine-payload-native-activation-20261130.md). The bounded
research harness and raw emulator/log evidence are also archived as
`gt3_da02_pine_payload_guarded_activation_20261130.zip` with SHA-256
`6fab702165136025f5aef1d6b7663adcb58b6079efadfd2a4ce4713924eb79fd`.
Keep PR #38 draft pending a guest-owned atomic reservation/commit path.


## DA02 live failure injection: prevent false completion after a skipped patch chunk

A **new stock PCSX2 failure-injection run** invalidated the previous
independent-chunk one-shot stage marker: forcing only the *third* guarded
VSync chunk to refuse left **446 adapter bytes unwritten**, but later
chunks still applied all 11 native heap edits and the first-instruction
completion sentinel. The 14 original hooks stayed unchanged, but this
is **not a complete install**. Do not use the old single-sentinel
generator for staging or admission.

The research generator is corrected in commit `b683ddc`: an unused
staging word at `guest_base+0xFFC` is checked and incremented from 0
through 5, committed **last in each chunk**. The next chunk requires
the previous marker, so a failed middle chunk cannot unlock final heap
edits, the first adapter instruction or the final completion marker.

**Live repaired failure test:** intentionally reject the third chunk;
the repaired marker stopped at 2/5, first instruction stayed zero, 969
bytes of adapter code remained absent, native heap metadata and all 14
hooks stayed original, PCSX2 kept running, and the incomplete arena was
not reused. **Live repaired success test:** five chained chunks applied
all 695 code/heap writes without PINE installation writes, followed by
the original 14 hooks. GT3 entered its real i.LINK Battle, activated the
native PFWE worker (heartbeat 33 -> 111), accepted a STATUS callback with
generation-bound ACK and exact game-side 76-byte effects, then remained
alive through a PINE observer disconnect/reconnect (heartbeat 238).
Both experiments ended with normal owned test cleanup.

Six focused tests pass; the exact tested source/test blobs match the
commit. Full record and failure-injection logs:
[DA02 chained VSync stage](../reports/gt3-da02-pnach-chained-guard-failure-injection-20261130.md).

This closes the **specific premature-completion defect** only. It does
NOT establish guest allocator ownership, IOP quiescence, atomic multiword
commit, rollback, trusted reset epoch or production non-owning attachment.
The previous raw F9/TLB counterexample also remains valid. Preserve
native PFWE/ACK/replay code. PR #38 remains draft.


## DA02: PINE payload, single CPU-thread commit, reset/reinstall verified

**2026-11-30 stock PCSX2 2.9.129 / original GT3 USA v1.10 live evidence.**
PINE transferred the **full 2,736-byte compiled resident executable** into
an unused arena under the disposable VM's observed pause, preserving all
original native hooks and heap metadata. Stock PCSX2's CPU-thread F9
patch mechanism then applied **the 11 heap reservation edits and 14 native
hooks in one guarded VSync command group**, with **176 halfword
preconditions** and a single-use last-hook sentinel. Unlike two separately
reloaded phases, there is no guest EE execution window *between* heap
reservation and hook writes in that VSync pass. This is **not** an atomic
contract against IOP execution, VM reset or concurrent PINE changes.

In an actual GT3 i.LINK Battle, the existing experimental PFWE worker
executed, native STATUS acknowledgement **ID 1** succeeded, and the
game's 76-byte status memory matched exactly. The VM then underwent
**F8 reset with the same PCSX2 PID and PINE Unix inode**; the first
adapter disappeared. A **new** independently connected PINE client
strictly verified the original initialized GT3 prelink, staged a new
2,736-byte resident at a *different* arena with a *new* generation,
activated through the same **one guarded F9 pass**, and observed
the second real worker and native STATUS ACK ID 1. An intentionally
injected **old-generation** callback faulted with code 4 and did not
advance the ACK or alter native status. The test emulator remained alive
through final PINE disconnection; the separately owned disposable test
harness then terminated its own emulator/hub/Xvfb normally (all exit 0).
No OOM events were observed.

A separate **two-F9-pass** reset test exposed five native free-list fields
changing between reservation and hook activation; its safety gate correctly
refused hooks. A separate early one-pass harness incorrectly considered
normal post-activation free-list mutations a fault; the final successful
run verified the **immutable allocated-Rep markers, code and all hooks**
instead. Neither result proves universal native allocator quiescence.

**Full evidence and limitations:** [PINE single-pass reset recovery](
../reports/gt3-da02-pine-singlepass-reset-20261130.md); exact experimental
script and stock emulator logs in
`gt3_da02_pine_singlepass_reset_recovery_20261130.zip` SHA-256
`c90b22444b9b6b8e11cb3025d523ebad3516483e82085b12653e7649f2efcbeb`.

**What is still required before independent automatic attachment:** a
guest-owned allocator/commit/quiescence transaction, robust continuous
execution/JIT/IOP and reset-generation proof, non-owning partial-failure
cleanup and pending RPC reconciliation, then actual **two** physical GT3
emulators through PiNE.LINK. Keep PR #38 **draft**, existing PFWE/ACK/replay
and mainline managed path unchanged. No automatic writable installation.


## DA02: CPU-thread hook admission and reset recovery after staging failure (2026-11-30)

**New live qualification:** The separate 14-hook VSync activation phase has
been made *conditionally one-shot* in the research-only
`pnach_vsync_activation.py` generator (commit `303c338`). At the actual
stock PCSX2 2.9.129 EE CPU-thread VSync patch point, **106 halfword guards**
verify stage marker 5, original PFWE handler, native heap metadata, original
14 GT3 hooks, original executable/pre-link anchors and selected linked
code words. All 14 hooks are written consecutively, with the separate
activation marker written **last**. The patch generator itself performs
no PINE writes, file writes, emulator controls or native publication.

A deliberate false PFWE condition on a fresh original GT3 VM left the
entire already-staged arena intact, **all 14 hooks original**, activation
marker zero, and PCSX2 running. A separately launched disposable stock
VM with correct conditions completed activation, entered original Arcade >
i.LINK Battle, registered the native adapter, advanced heartbeat 33 to
111, returned generation-bound **PFWE STATUS ACK ID 1**, and produced the
exact 76-byte GT3 native status effect. An independent PINE connection
then observed the same worker at heartbeat 238 while PCSX2 was alive.
Six focused tests passed; exact new source/test blob IDs match GitHub.

**Recovery qualification:** another two live disposable GT3 trials
performed normal **F8 guest VM reset** after (1) a chain refusal at stage
2/5, before heap metadata edits and hook activation, and (2) all 695
stage words plus 11 native heap metadata edits but a deliberately
refused 14-hook activation. Both resets erased old staging and allowed
the original pre-link driver and registered original PFWE handler to
return, with the **same PCSX2 PID and PINE Unix socket inode**. Fresh
PINE observers connected and disconnected without terminating the
emulator. The owning scratch research harness separately shut down all
test processes normally afterward.

This proves a **manual/reset-based recovery boundary**, not native
heap hot-free, rollback of an in-flight activation, preserving current
gameplay, trustable savestate epoch, guest allocator exclusivity or
production non-owned automatic installation. All previous PFWE
acknowledgement and replay-rejection code remains unchanged.

Full source, emulator logs, hashes, opt-in reproductions and remaining
risks: [DA02 VSync admission and F8 recovery](
../reports/gt3-da02-vsync-activation-reset-recovery-20261130.md).
The research branch remains a **draft**; independent native
multiplayer and safe guest-owned installation are still open.


## DA02 stock native guest-owned allocation and temporary bootstrap restoration

**Major live result, 2026-11-30:** Original GT3 USA v1.10 on unmodified
PCSX2 2.9.129 successfully called its **own native
memalign(64,32768)** through an opt-in post-initialization stock F9
allocator bootstrap. The returned guest-owned 32 KiB block at
`0x00AC4140` was zero-initialized by the emulator's supported
CPU-thread EXTENDED bulk-fill, received the existing 2,736-byte
PFWE/STATUS-ACK resident via five chained F9 code patches, and
activated all 14 original hooks through the guarded CPU-thread
hook phase. **Neither PINE nor a host-forged native free-list edit
was used to install the resident.** GT3's actual i.LINK Battle
registered the relocated PFWE callback, acknowledged STATUS
ID 1 under the correct generation, changed the original 76-byte
status block exactly, and survived an observer disconnect/reconnect.
The owning research harness shut down its disposable VM only after
the callback test.

A second stock live trial **also restored the entire temporary
borrowed 1 KiB allocator code cave** (originally all zero) and the
single temporary native malloc hook to original bytes via F9
*before* the relocated PFWE resident was activated. Exactly three
intermediate words had changed during execution, all known
bootstrap self-state (phase, pointer, call counter). After the
guarded F9 cleanup, full 1 KiB readback was original zero and
the game-owned 32 KiB allocated Rep flags remained intact.
The second native PFWE handoff, STATUS ACK, exact game status
and independent PINE reconnection passed on the cleaned VM.
No PINE installation writes in either experiment.

[Full game-owned native installation and bootstrap restoration report](
../reports/gt3-da02-guest-owned-adapter-boot-restoration-20261130.md)
and its separately exported exact scripts and native emulator logs
are available. **Still not production-safe non-owning hot attach:**
the temporary bootstrap region is **borrowed during its execution**,
so post-call restoration does not prove a full execution/quiescence
lease. Trusted savestate/reset identity, safe resident deinstallation,
in-flight RPC reconciliation and two actual GT3 physical emulator
instances remain to qualify. Keep PR #38 **draft**; preserve the
verified PFWE/ACK/replay implementation unchanged.


### DA02: F8 guest reset after game-owned PFWE adapter execution

A further independent disposable **stock PCSX2 2.9.129** original
GT3 v1.10 live trial repeated the complete guest-owned 32KiB
allocation and original-byte temporary-bootstrap restoration,
then entered i.LINK Battle, acknowledged PFWE STATUS ID 1 with exact
76-byte native game effects, and survived observer reconnection.
**Native F8 VM reset** erased the old resident code/generation and
both installation markers while retaining the same **PCSX2 PID 30686**
and **PINE socket inode 1325609**. The original GT3 malloc hook,
PFWE handler, full prelink state and all-zero former bootstrap region
returned; a new independent PINE client discovered that original
reset guest without terminating PCSX2. The owned test VM/hub/Xvfb
then exited normally (0/0/0).

Exact logs and bounded harness are archived as
`gt3_da02_game_owned_native_reset_recovery_20261130.zip` (SHA256
`95a673f7190b91052f8d3891ec30d82bfab4c8db1b5b178ba1bfa9f16aaf4a69`);
the [guest-owned bootstrap report](
../reports/gt3-da02-guest-owned-adapter-boot-restoration-20261130.md)
contains reproducibility hashes. This proves a **destructive guest reset
recovery** without emulator relaunch, not undisturbed multiplayer
rejoin or an authenticated VM epoch. Keep PR #38 draft.


## DA02 PINE-only guest-owned allocation and 14-hook commit, live (2026-11-30)

Two fresh controlled GT3 USA 1.10 **stock PCSX2 2.9.129** instances
(each independently launched, disposable and separately owned) now
demonstrate **zero `.pnach` / zero F9 installation**. PINE supplied
a 1KiB research bootstrap while paused and wrote **one** startup malloc
instruction. A real GT3 native malloc call entered the guest bootstrap,
which used **GT3 memalign(64,32768)** to reserve its own adapter block
without external 11-word allocator patching. PINE then staged a **3,472-byte
resident** in this *native-owned* block: an **unchanged 2,736-byte
PFWE/STATUS-ACK prefix** and a **736-byte guest-side commit/table**.

With all fourteen original SIF sites still untouched, PINE sent only a
data commit command. The guest verified native heap ownership, original
server/queue, code FNV and all original hook instructions; inside a GT3
`DIntr`/`EIntr` section it installed the **14 hooks itself**, requested
EE cache flush and returned a success marker. It **self-restored** the
single initial malloc hook. Real GT3 i.LINK Battle started the existing
PFWE worker; **STATUS ACK ID 1**, correct generation, fault 0 and exact
**76-byte** original native GT3 status effect verified. The PINE client
disconnected while the stock emulator remained alive; owned scratch
processes exited **0/0/0**.

A separate **PINE-only** fault-injection VM deliberately corrupted one
word in the still-unexecuted native-owned image. The guest rejected
**before all 14 original hooks**, freed its native heap allocation
(Rep markers returned to zero), restored the bootstrap original word,
and kept the game/emulator running through host PINE disconnect; all
owned test processes exited 0. **Nine** new focused build/ABI tests
passed; the original verified PFWE code and managed relay were untouched.

**What this does and does not close:** This resolves the need for **25
native F9 heap/hook edits in controlled research trials** and provides a
guest-owned **pre-commit abort/free**. It does **not** grant an exclusive
execution/JIT coherency lease for the first **one-word PINE hot hook**,
ownership of the fixed 1KiB bootstrap code cave, protection from VM
reset halfway through guest commit, rollback after partial hook writes,
or safe post-commit detach. Stock PCSX2's PINE writes remain direct
vtlb RAM writes, not CPU-thread serialized transactional operations.
Therefore the result does **not yet qualify automatic attachment into
arbitrary independently running user-owned PCSX2 instances**, nor two
live native GT3 peers. PR #38 **remains draft**.

[Full PINE-only guest commit and abort report](
../reports/gt3-da02-pine-only-guest-commit-20261130.md).
Research source, reproducible scratch harnesses and native PCSX2 logs:
`gt3_da02_pine_guest_owned_commit_evidence_20261130.zip`,
SHA-256 `8354e73006bc31cb86fe65d595cf9fb7f9a56497b4d5c72d6595b26e2e76973d`.
The next actual supported-integration task is replacing the **one
unsafe initial bootstrap instruction** with a proven GT3/stock PCSX2
execution safe point, and then qualifying mid-commit reset and hot-free.


## DA02 follow-up: receive-frame alias and supported stock boot boundary (2026-11-30)

**Safety correction:** The previous 1KiB guest bootstrap at `0x0049ED40`
overlaps the **entire GT3 native i.LINK receive-frame buffer** from the
original project protocol manifest (`receive_frames=0x0049ED40`,
`send_frame=0x0049F140`). It was **not** an exclusively owned code cave.
Previously successful disposable prelink experiments do **not** establish
that storing executable code there is safe during true multiplayer.
The historical bootstrap builder now **rejects by default** and only
permits explicit disposable-research invocation; it is not an automatic
installer. The production PFWE and managed paths are unchanged.

**Stock emulator boot alternative:** PCSX2 2.9.129's supported `-elf`
option successfully launched the **original GT3 ISO** with its
unchanged extracted ELF, preserving retail identity. A strict-hash,
research-only ELF override generator now adds a **dedicated executable
PT_LOAD at `0x01050000` and separate writable handshake PT_LOAD at
`0x01052000`**. With its entrypoint in the new ELF-owned code, a
live stock emulator executed a bounded guest rendezvous; PINE wrote
**only a data command**, and original GT3 initialized normally. A
separate live **no-host** run verified bounded timeout resumes original
GT3 with **no PINE writes**. Both disposable VM/Xvfb process pairs
exited 0. There was no .pnach, F9, Cabinet Manager or hot guest
executable write. The compiler-generated research ELF reproduced the
live image byte-for-byte. Focused tests **15/15** passed (six new
boot/collision tests plus nine retained native-commit builder tests).

**Important limitation:** The added high ELF regions are **overwritten
during GT3's native core startup**, and modified ELF CRC
(`1bc5bcda`) differs from original retail CRC (`8aa991b0`).
Thus this closes the *initial executable entrypoint and data-command
boundary in a controlled boot-override workflow*, **not** the persistent
game-native allocator handoff, automatic hot attachment, or two-emulator
native link. A separate read-only stock Linux experiment verified that
an OS debugger can stop PCSX2's EE `CPU Thread` while PINE Server
still answers, but that is not a portable PINE execution lease.

**See** [DA02 stock ELF boot boundary report](
../reports/gt3-da02-stock-elf-boot-boundary-20261130.md). Raw code,
synthetic tests, test harnesses and native logs (no game/BIOS/ELF
binary): `gt3_da02_boot_boundary_evidence_20261130.zip`,
SHA-256 `645daec6d32adb1e38a63cf53996184269b694955935c4d68cf99ff787fcb9fe`.

**Still unresolved:** persistently transition from the supported
ELF-owned startup routine to native GT3 memalign and the already
verified 14-hook guest-owned commit *after core initialization*, while
preserving reset, IOP/JIT and partial-failure safety. Existing
PFWE/ACK/replay work is retained untouched. PR #38 **stays draft**,
without unattended executable PINE writes.


## DA02 Linux native-reserved bootstrap boundary (2026-11-30)

A controlled **stock PCSX2 2.9.129 / GT3 USA 1.10 / owned disposable Linux VM** now demonstrates the replacement of the previously borrowed i.LINK receive-frame **bootstrap storage** and a partially qualified replacement of the initial unsafe one-word hot patch boundary. The original `0x0049ED40` code cave is disqualified: it is the live original driver `receive_frames` buffer, and `0x0049F000` state overlaps it.

Under an **acknowledged OS ptrace EE CPU-thread stop**, independent stock PINE IPC remains responsive; original GT3 native free-list structure was validated and a native 32 KiB bootstrap block was reserved by bounded host structural edits. A relocated 1 KiB bootstrap was transferred by PINE into that reserved block. Actual stock GT3 code executed that MIPS bootstrap; the guest called its own `memalign(64,32768)`, receiving `0x00933580`, then restored the single original malloc instruction without any `.pnach`. Separately, an explicit pre-commit abort invoked guest-native `free` for the secondary block, with the **guest-recorded** native free-list head coalescing from `0x0093B580` to `0x00933550`. All **14 original integration hooks** remained original on the final live abort trial, and PCSX2 stayed running.

**Not yet production-safe:** the initial 32 KiB host-synthesized heap split is not the game's own allocator call and its bootstrap block is deliberately not freed. Linux ptrace only stops the EE CPU thread in this test, is permission-limited and cannot guarantee a PCSX2-wide VM-reset/JIT lease, nor independently validate live IOP/other-thread work. The new full bootstrap source now uses its own `BOOT_BASE+0x2C0` command mailbox, but its **PFWE payload plus 14-hook commit** has not yet been integrated and live-tested from that replacement entry mechanism. Partial-commit recovery, resident hot-free, reset-epoch and two-native-emulator GT3 multiplayer remain pending. Production direct auto-writes remain disabled and **PR #38 stays draft**.

Exact procedures, narrow live results, initial stale-header interpretation counterexample and qualification gates: [DA02 Linux EE boundary and native-reserved bootstrap report](../reports/gt3-da02-linux-ee-ptrace-boundary-20261130.md).


## DA02 stock native-reserved full PFWE integration (2026-11-30): controlled live PASS

**This supersedes the earlier native-reserved-marker-only / pre-commit-abort milestone above.** Three independently launched disposable original GT3 USA 1.10 stock PCSX2 2.9.129 Linux VMs tested the completed path with no `.pnach`/F9/Cabinet Manager and no writes into GT3's original `0x0049ED40` receive-frame buffer.

A positively acknowledged Linux `ptrace` EE CPU-thread stop allowed PINE to reserve a structurally validated **32 KiB native bootstrap block at `0x004B2C80`** and install the **single temporary original malloc redirect**. Guest execution then called original GT3 `memalign(64,32768)` and obtained **`0x00933580`**. PINE transferred the **unchanged 2,736-byte PFWE/STATUS-ACK adapter** plus **736-byte guest 14-hook commit routine**, verified all **3,472 bytes**, and published only a **data command**. The **guest committed all 14 audited original SIF/PFWE hooks itself** and restored the temporary original malloc word. A separate corrupted-prefix test was rejected before hook installation, preserving all 14 original words and leaving stock PCSX2 alive.

The successful installed guest entered **actual Arcade → i.LINK Battle**, registered native handler **`0x009338D0`**, completed handoff, started worker **thread 21** with correct generation **`0x8C21F539`**, and continued its heartbeat. Synthetic two-member STATUS events **1 and 2** returned matching generation-bound ACKs; their 76-byte payloads exactly matched the original game status block. Replaying ID 2 with changed payload produced fault 4 without advancing ACK or changing game status. Fresh independent PINE observation after IPC disconnect succeeded while emulator stayed running. All three owned VMs exited normally during separate cleanup, OOM kill 0. Seven original guest source/linker Git blobs exactly match the tested source; local three focused integration tests passed. New narrow cross-path offline regression `tests/test_gt3_native_reserved_full_integration.py` added.

**Still draft/no production auto writes:** first bootstrap block relies on **host-synthesized native free-list edits** and is not freed; OS EE stop is not PCSX2-wide reset/savestate/IOP/JIT exclusion; the first original executable word is still an externally written one-word redirect; partial 14-hook interruption, native worker retirement/free, trusted reset epoch and actual two-physical-console multiplayer remain unqualified. This is a significant **controlled** native-installation result, not unattended non-owning attachment authorization.

Full detailed source and live evidence: [native-reserved full PFWE report](../reports/gt3-da02-native-reserved-full-pfwe-live-20261130.md). Evidence archive SHA-256: `4668eeee5a196b67b5d0cf91966b64698215b0ef0a3420c60b9fad82f5e623b2`. Keep PR #38 **draft**.


## DA02 controlled interrupted-commit recovery, native bootstrap retirement and observed guest-epoch loss

**November 30, 2026, 5:33 PM MST checkpoint and follow-up (stock Linux PCSX2 2.9.129, GT3 USA 1.10, owned/disposable).** The recovery-only MIPS guest commit was deliberately held after 1, 7, 13 and 14 hook writes. In **four independent controlled runs**, it verified the partial proposals, rolled back the written subset in reverse order under the guest DIntr boundary, rechecked all **14 original GT3 hook words**, and self-restored the temporary malloc hook. All four processes remained running and cleaned up normally. This does **not** demonstrate recovery from a sudden reset/crash between instructions.

**Positive-only bootstrap retirement was live demonstrated**: after all 14 hooks committed, the bootstrap tail-jumped to an epilogue executing from the separately native-memalign-owned resident and released its own original structurally reserved block through GT3's native free. A fresh stock VM observed **RTOK**, correct original malloc, all 14 proposed hook words, and native free-list head **0x0093B580 → 0x004B2C70**; it exited 0. Another fresh run used a relocated bootstrap at **0x00520040**, emitted RTOK and freed to head **0x00520000**. Both paths left the verified original 2,736-byte PFWE prefix unchanged.

**Observed same-process VM epoch loss passed:** stock PINE SaveState recorded unmodified original GT3 before installation. After guest commit and bootstrap retirement, stock PINE LoadState restored all **14 original hook words** while emulator PID, kernel process-start time and PINE Unix socket inode remained identical. The separate sticky read-only continuity gate rejects such observed resident loss, and its seven focused local tests passed; it never authorizes guest writes or claims a trustworthy emulator reset epoch. Note: this scratch PCSX2 profile mapped F8 to Screenshot, so GUI F8 attempts were not counted as reset evidence.

**Remaining production blockers are real:** stock PINE provides no authoritative VM reset/savestate event or continuous global execution/JIT/IOP exclusion. A savestate restoring identical adapter memory between samples can evade any read-only fingerprint gate. Guest-native worker hot-unload and arbitrary crash-between-writes rollback are unqualified. **Keep PR #38 draft; production automatic writes remain disabled.**

Detailed report: [DA02 rollback, bootstrap retirement and lifecycle observations](../reports/gt3-da02-rollback-retire-lifecycle-20261130.md). Research evidence ZIP SHA-256 `c7bd0f19a1a131b8942143861990639d473504af9c9fc1dceb260097eb6b700d`.

  
## DA02 live rollback, bootstrap retirement, savestate continuity gate (2026-11-30)

Following the native-reserved full PFWE live integration, **four owned/disposable stock PCSX2 2.9.129 Linux VMs** deliberately stopped the guest commit after **1/7/13/14** of fourteen audited writes. Under guest interrupt-exclusion, its research-only rollback validated already-proposed words, rewrote original hook instructions in reverse order, verified all fourteen originals and restored original malloc, with each emulator surviving. This is *cooperative guest-still-running rollback*, not arbitrary crash/reset atomicity.

A separate full-success native-reserved bootstrap trial returned execution to the independently `memalign`-owned resident before freeing the bootstrap block via **GT3's own native free**; the guest reported `RTOK`, original malloc remained restored, all fourteen proposed hooks persisted, native free-list head changed as expected, and PCSX2 stayed alive. The bootstrap is no longer permanently leaked in this controlled path. Active PFWE resident hot-free is **not** qualified.

A stock **PINE savestate load** after full commit/retirement restored the preinstallation VM: 14 original GT3 hooks returned and the resident disappeared **without changing PCSX2 PID, process start time or PINE socket inode**. This demonstrates that emulator-process identity does not establish guest-adapter continuity. The new `NativeSessionContinuity` observer is deliberately **read-only** and sticky-faults on process/socket, hooks/image, PFWE owner, worker, generation, heartbeat/ACK or sampling-gap inconsistencies. Seven focused local tests passed. Its `write_authorized` and `reset_epoch_proven` remain false, because an indistinguishable savestate restore between observations cannot be detected without a trusted emulator VM epoch. A prior **F8 test is invalid**: F8 was a screenshot shortcut, not an observed reset.

[Live qualification and exact limits](../reports/gt3-da02-rollback-retirement-lifecycle-20261130.md). Evidence SHA-256: `70a1a1c97819b7f91b14ee6a49b5f38a230433b177b27e1e9ecbdeddc32f2911`. **Keep PR #38 draft; no unattended writable attachment.** The next required gates are truly unexpected reset/crash mid-commit, VM/JIT-wide exclusion and a trustworthy reset/savestate epoch contract.
