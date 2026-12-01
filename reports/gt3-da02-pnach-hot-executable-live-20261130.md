# GT3 DA02: stock PCSX2 native executable-patch reload and restoration

**Date:** 2026-11-30  
**Scope:** single disposable research VM, original GT3 USA 1.10, stock PCSX2 2.9.129 Linux. **Not independent writable adapter installation.**

## Why this experiment

A prior completed stock VM test showed a previously executing resident worker's
ADDIU heartbeat instruction could be changed from +1 to +2 through PINE while
the VM was paused, with new code execution observed after resume and a valid
native PFWE STATUS acknowledgement. This qualified one code path, not an
exclusive pause or general recompiler-cache contract.

The follow-up tested a **supported alternative**: PCSX2's native per-game
`.pnach` patch loader and built-in `Reload Patches` hotkey (F9).
The goal was executable-code mutation **without any PINE executable-code
writes after native staging**. This experiment was not about discovering
additional hubs or building another offline gate.

## Controlled method

- One independently launched original GT3 USA v1.10 on unmodified Linux
  PCSX2 2.9.129. Isolated profile, Unix PINE, software graphics and
  disposable process containment in the external research harness.
- The existing **unchanged** 2,736-byte opt-in native PFWE handoff and
  STATUS-ACK guest was installed by the original **disposable** research
  staging path while VM-paused. This stage did make executable guest writes.
  The test does **not** qualify an unowned installation.
- Using normal GT3 controls, entered Arcade Mode > i.LINK Battle.
  Native handler handoff completed: `native_ignore=0x00AFC790`,
  `handoff=1`, `ready=1`, thread ID 21, heartbeat 10.
- Identified the *already executed* worker heartbeat instruction at
  `0x00AFC8C0`, original machine word `0x25AD0001` (ADDIU +1).
  Baseline heartbeat samples: `[10,40,69,98,127]`.
- Created a per-game patch file
  `patches/PBPX-95503_8AA991B0.pnach` containing one research instruction
  replacement `patch=1,EE,00AFC8C0,word,25AD0002`, then invoked PCSX2's
  **F9 Reload Patches** while VM **running**, without pausing and **without
  writing executable RAM through PINE**.
- PCSX2's native emulator log confirmed a new game patch load at 132.463 s.
  PINE *readback* showed `0x25AD0002`. The **24** subsequent live worker
  heartbeat samples were
  `[426,454,480,512,550,588,628,674,694,726,760,792,830,870,916,942,968,1000,1032,1072,1110,1156,1182,1208]`,
  with **only even parity**. This is consistent with repeated execution
  of the new +2 increment in the already-running resident loop.
- Modified the same `.pnach` line back to `0x25AD0001` and invoked F9
  again. The emulator log confirmed the second new game patch load at
  135.316 s and readback restored the old instruction. The **36** subsequent
  heartbeat samples included **both odd and even parity**:
  `[1401,1414,1430,1446,1463,1479,1502,1521,1544,1567,1580,1596,1612,1629,1647,1668,1687,1710,1733,1746,1762,1778,1795,1811,1832,1853,1876,1899,1912,1928,1941,1961,1977,1997,2019,2042]`.
  This is consistent with restoring the +1 increment. The two-sided
  +1 → +2 → +1 result provides stronger causal evidence than a single
  final readback.
- The test **explicitly restored** the original word before removing the
  patch file. After deletion and another F9 reload, readback still matched
  `0x25AD0001`. Removing a patch alone is not an undo operation.
- The native PFWE STATUS callback still worked: the experimental resident
  returned `AckSample(generation=2289654231, returned_id=1,
  returned_generation=2289654231, fault=0, event_state=0)`. The
  test separately confirmed the original GT3 76-byte native status
  block exactly matched the callback payload.
- F8 native VM reset erased resident bytes; generation and worker proof
  became zero despite unchanged PCSX2 PID and PINE Unix socket inode.
  The **committed** reset-aware `ResidentNode._check(paused=False)`
  correctly rejected stale resident continuity. A PINE connection
  was closed while the emulator was still alive. The disposable test
  harness then cleaned up all processes normally (emulator, hub and
  Xvfb exit codes 0/0/0). No OOM or OOM-kill events.
- The live harness wrote a success marker. The known-good managed
  production relay and default adapter were not changed.

## Source-backed interpretation

In supplied PCSX2 source, `pcsx2/Patch.cpp` implements game patches
using `EEMemoryInterface::IdempotentWrite32`, and
`VMManager.cpp::VSyncOnCPUThread()` applies VSync patches as part of
the emulator's native CPU execution lifecycle. The F9 reload UI and
PINE readback plus observed guest behavior demonstrate that the
supported patch loader can update one **already-executing** EE
instruction on this stock build.

This does **not** prove which internal cache-invalidation mechanism
made the new code visible, exhaustively qualify every code region or
renderer/CPU configuration, or establish an atomic multiword
installation transaction. PINE remains a separate, unsynchronized
observer and has no trusted VM reset epoch or exclusive pause lease.

The patch address in this experiment came from the **already allocated
and linked** experimental resident. It is not a stable hardcoded hook
address for use before the adapter is installed, and an arbitrary
user profile must not be patched with it. Existing
guest-owned allocator/reservation and complete PFWE/PFIM/PFIS activation
remain to be established through a safe native bootstrap.

## Reproducibility

Research scripts depend on isolated temporary paths and deliberately
start/clean up **disposable** test VMs; do not invoke them against a
normal personal PCSX2 process without adapting the harness.

- Complete experiment log SHA-256:
  `22858b8df11b886d2fc9c88e6408be249deda520511be77296f5574da9f03a02`
- Exact controlled experiment script SHA-256:
  `977f466f2a117bbda5f3aacb799c13318fde8e3043fc210f663a6e635d26659d`
- Companion paused-PINE execution experiment log SHA-256:
  `35481876fe9be1aa21119321f7ac16cf9d3aeaf4ac6c8df046c99581fc3cfc4c`
- Focused resident reset-guard tests: 9 passed, zero errors/failures;
  log SHA-256 `ecaf0d19564ac1b26d834cd0eb5653ec62764f9ec9b824f863e5bd8c7fc5fda5`.
- Evidence-only ZIP (no game, BIOS, PCSX2 executable):
  `gt3_da02_live_executable_coherency_20261130.zip`, SHA-256
  `c8994f6c8037f9a7828119fc69df1bcf22a26b5940f5f7876a23df1c2574422a`.

## DA02 decision

**Proven narrowly:** stock PCSX2's supported per-game patch reload can
change and restore an already executing resident EE instruction while
the VM runs, with live behavioral evidence and the existing native
PFWE STATUS acknowledgement preserved. The reset-aware resident guard
rejects observed reset without assuming PID/socket turnover.

**Still unqualified:** independent safe initial 32 KiB allocation,
multiword code/hook installation and commit, guest-owned exclusive
activation/quiescence, trustworthy reset/save-state epoch,
non-owning writable reconnection with pending RPC reconciliation,
hot uninstallation and actual two-console GT3 native multiplayer.

Next integration experiment should use a **small opt-in supported game
bootstrap patch at ELF load**, then make the guest allocate/publish its
resident under its own lifecycle and generation contract.
If that cannot provide adequate exclusive ownership, investigate a
narrowly scoped optional PCSX2 transaction interface. Do not make a
custom emulator mandatory merely because stock PINE lacks atomic writes.

**Keep PR #38 draft. Do not enable automatic writable direct attachment.**
