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

14 standalone and 11 common-hub synthetic test cases are present. Local GitHub
clone was blocked by DNS resolution in the execution container. No tests have
been executed in this pass; full checkout and CI results are needed. No live
GT3 session, writable direct attachment, or release qualification is claimed.

## Next implementation gate

Audit native adapter installation separately from process ownership. The first
writable candidate must establish a safe guest execution boundary, qualified
allocation and instruction-cache coherency, and a failure contract that does not
terminate external emulators. Do not activate the protocol merely because all
slots report prelink-candidate. Retain the working managed relay as a test path
until a non-owning resident adapter has passed native gameplay and disconnect
qualification.
