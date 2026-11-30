# GT3 direct attachment — DA01 foundation

## Product direction

PiNE.LINK is a virtual communication hub, not an emulator supervisor. GT3
should eventually attach to independently booted stock PCSX2 instances using
the same automatic discovery and eight-slot connection model as other games.
The native game owns menus, configuration, saves and process lifecycle.
The Cabinet Manager remains optional provisioning and disposable test tooling
until the direct path is qualified. This branch is independent of Cobra PR #37;
reuse its qualified non-owning lifecycle primitives later rather than coupling
two experimental changes.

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

This is an explicit diagnostic, not normal automatic discovery or a playable
GT3 connection. No waiting/retry before pinning in this initial revision.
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
- [ ] Integrate read-only automatic hub discovery, pre-pin bounded acquisition
  and shared non-owning identity/lease primitives after Cobra direct work.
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

14 synthetic test cases added; not executed in this turn because both local
execution interfaces were unavailable. No live tests, no full regression,
no writable direct session. Review CI and repeat on the actual checkout.
