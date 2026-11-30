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
