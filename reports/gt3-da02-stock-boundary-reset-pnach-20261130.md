# GT3 DA02: stock execution boundary, reset lifecycle and native patch experiments

**Date:** 2026-11-30  
**Platform:** unmodified stock PCSX2 2.9.129 Linux, original Gran Turismo 3 USA v1.10 (CRC `8AA991B0`), independent disposable scratch profiles, no Cabinet Manager launch.  
**Status:** partial live qualification only. **No independent writable resident installation or general EE JIT coherency guarantee.**

## Objective and implementation

Do not rebuild the working 14-hook / PFWE STATUS-ACK guest. Determine whether stock PCSX2 exposes a non-owning safe installation boundary, what survives reset, and whether a supported stock integration mechanism might replace unguarded direct PINE writes.

Source fix: commit `939b1b2b5cfe2fee22f49a0fb5efa3a6956662a8` adds staged-code prefix and all 14 installed-site readbacks to `ResidentNode._check()`, so an observed reset or code replacement cannot silently reuse a former staged/bound resident just because process and PINE socket continuity still hold. It remains an observed-state defense, **not** a VM epoch or atomic guard. Two new reset/retained-transport regression tests passed. The exact tested local code/test Git blob SHAs matched the committed tree:

- `research/gt3/resident_nodes.py`: `0fd9b2f061e6587b6f2887a9f2a300e20900c426`
- `tests/test_gt3_resident_nodes.py`: `a3c6710924205cd4d4019b332798eeaf64b40852`

## Stock PCSX2 source audit (supplied PCSX2 2.9.129 source)

- `pcsx2/PINE.cpp` handles VM state/status and direct guest RAM read/write on its PINE server. The published status is a sample, not a leased pause, an exclusive CPU-thread transaction or a reset generation. `MsgWrite32` uses `vtlb_ramWrite` (`pcsx2/vtlb.cpp`): a direct mapped-memory copy, not an explicit code-cache synchronization.
- `pcsx2/VMManager.cpp` `VMManager::Reset` (around lines 1799–1840) explicitly resets the EE recompiler/execution caches and guest memory. It need not destroy the emulator process or existing socket.
- Stock `ReloadPatches` hotkey (`pcsx2/Hotkeys.cpp` ~243–250) dispatches `VMManager::ReloadPatches` through `Host::RunOnCPUThread`. Per-game `.pnach` entries are loaded by `pcsx2/Patch.cpp`; enabled continuous patches are applied from `Patch::ApplyVsyncPatches`. The EE patch writer is `EEMemoryInterface::Write32`, using `memWrite32` / `vtlb_memWrite` instead of PINE's `vtlb_ramWrite`. This is a *supported CPU-thread patch path*, but its mere use does not provide all-or-nothing multiword installation, guest heap ownership, a reliable epoch, full adapter removal or proof of EE recompilation coherency after hot code patching.

## Live trial A: reset erases resident despite surviving process/socket

Purpose-built bounded harness staged the existing opt-in **2,736-byte** PFWE handoff/STATUS-ack adapter with **existing explicitly disposable research safeguards**, while stock PCSX2 was paused through the normal UI hotkey. It resumed normally. The emulator's ordinary F8 VM reset then produced:

- The **same PCSX2 PID**, same Unix PINE socket inode and recognisable GT3 revision;
- Installed code prefix erased, integration sites no longer matched the staged opcodes;
- Old adapter build-generation marker and worker proof marker read as zero;
- The previous `ResidentNode._check(paused=False)` **incorrectly accepted** the stale resident.

The reset was sampled during the reboot; `0/14` sites matched the original hooks **at that instant** because the original executable had not finished reloading. This is not evidence original hooks failed to come back after the full reboot.

The fix above then underwent a **separate fresh live test** with stock PCSX2 and the same opt-in adapter. The same stale-adapter condition was reproduced with the same PID and socket. The **modified `ResidentNode._check(paused=False)` rejected** the prior resident with:

```
InstallRejected: resident guest lost after VM reset or code change
```

Both bounded reset trials ended with **normal PCSX2 exit code 0**, not a kill/relaunch; no cgroup OOM or OOM-kill events. They did not enter a multiplayer session. The staged adapter was not restored after reset, so this is fail-closed loss detection, not reattachment.

## Live trial B: stock native game patch installation/reload/reconnection

Using a fresh stock GT3 profile with `EnablePatches=true`, a test-only per-game `PCSX2/patches/PBPX-95503_8AA991B0.pnach` contained:

```ini
gametitle=Gran Turismo 3 USA v1.10 disposable marker test
patch=1,EE,01F00000,word,13579BDF
```

Address `0x01F00000` was a **disposable inert data-marker location** for this experiment, not an approved adapter arena.

- Original boot applied marker `0x13579BDF` and PINE observed it.
- Replacing the on-disk patch with value `0x2468ACE0` and sending stock **F9 Reload Patches** updated the running game's memory to the new value, while the **same PID and socket** survived.
- Closing the PINE client and opening a fresh IPC connection found the new value; PCSX2 remained running and later exited normally (0).
- In a second run, stock **F8 reset** reloaded the game and a fresh copy of the active patch. Emulator log independently captured fresh ELF loading, `EE/iR5900 Recompiler Reset` and new `Found 1 game patches` messages. The game again exposed the updated marker with the **same process/socket**. The sampled data value alone cannot prove a reset occurred; the emulator log provides the independent reset evidence.

**Positive result:** stock PCSX2 supports a non-owning, CPU-thread-managed per-game patch route that can update guest **data** and reapply it across reset. It does not require Cabinet Manager ownership. No PINE memory writes were used for these trials.

## Live trial C: patch removal is not native uninstallation

A third fresh stock trial observed:

1. Initial `0x13579BDF` patch applied during boot.
2. Reloaded `0x2468ACE0` during running gameplay via F9.
3. **Deleted** the `.pnach` file and invoked F9 again. Guest memory still held `0x2468ACE0`. Disabling/removing a patch file does **not** roll back earlier RAM writes.
4. Created an explicit replacement patch writing `0`, invoked F9 and verified the guest data marker restored to `0` with the **same living emulator process and socket**.
5. Normal PCSX2 exit 0, no OOM.

Restoring this inert marker is **not equivalent to safely restoring code hooks**, retiring a running native thread, freeing a resident allocation, or quiescing PFWE traffic. The experiment deliberately did not touch executable memory or active adapter hooks.

## Earlier executable code/cache probes (superseded by bounded follow-up)

A separate bounded research probe identified the already-used resident worker heartbeat increment sequence (unique three-word original code sequence `8D8D0B08 / 25AD0001 / AD8D0B08`, offset `0x480` in the experimental candidate). Its intended test was to change `addiu ...,+1` to `+2` after the worker had executed, then inspect heartbeat deltas and re-test native STATUS acknowledgement.

This probe **did not reach the measurement**: one attempt had a wrong disassembly pattern and stopped before writing; another entered GT3's memory-card-only menu rather than native i.LINK Battle and also stopped before writing. **No executable modification occurred.** We have no live proof of stock EE recompilation coherency for a hot-written adapter, positive or negative. Treat adapter code readback, F9 data patch success and native callback success as separate observations.

## Preservation of existing native behavior

The default managed adapter/relay, opt-in guest handoff code, PFWE STATUS-ack protocol, sequence checks, and native replay rejection were **not modified**. Prior tests of guest-owned callback STATUS consumption and two acknowledged IDs plus replay fault remain the baseline; they were **not rerun** during these bounded execution-boundary trials. Only the staged/bound retained-resident guard changed. The experimental VM staging remained explicitly disposable. No new automatic writable direct-attachment route was opened.

## Evidence

Local retained research harnesses and logs, intentionally not containing commercial ISO or BIOS:

| Trial | Harness SHA-256 | Live log SHA-256 |
| --- | --- | --- |
| Original stale-reset proof | `83c6e8f8f436795182caa517c1b9a540b61d6af5c677b2dbaf4eca0ca1d03fb6` | `dc712cf365a62eb912c024088941c4256dd70901b7c9152a029f91105804089f` |
| Live fixed-guard confirmation | `c8da7cdbf556dd6e4332d7d259804acc99ceaebbdb059e605fb776a0deadc757` | `43f91be2c2058de8451a1d57194957aa24d48d919e16ccd13fec11b35a4253c4` |
| Native patch and IPC reconnect | `9626f6900377725f2690209369079ede478b44289e4a782641e96b092f9b4456` | `830e90d8ded668715bdb5911098cd23d417feb3ff50e496fc23067963bf9bce8` |
| Patch survives native reset | `959dbe18d312a6c600d874190b55f9cf998df965ab13fcdd4b97648f428560ca` | `bb30282ab713185efbe5ce1d515b0728ce407de9c7688a0a115b2a0d8c056328` |
| Patch removal and explicit data restore | `0cfadf8d46f69f0b251eb2071ae5e617985183da65f85be223d61b40af394952` | `8a8a36ee02fa7e826f3b47682e508162f22a26a0b7c14fd8ca179072aebcce57` |

All these trials used one original GT3 emulator at a time; no synthetic topology was presented as two live consoles. Final cgroup `oom=0`, `oom_kill=0`. The live fixed-guard test was run against the exact locally committed `ResidentNode._check` blob.


## Live trial D: already-executing resident EE instruction hot-patch (follow-up)

After the earlier inconclusive code probe, a **separate successful** stock
PCSX2 2.9.129 run resumed the same original GT3 USA 1.10 game and the
existing opt-in generation-bound PFWE/STATUS-ACK adapter. It was staged with
the *unchanged disposable research installer* into a freshly paused scratch
VM, then resumed and reached native **Arcade > i.LINK Battle** using the
actual game menus (not a synthetic worker). The guest completed PFWE handler
handoff, reported thread ID 24 and an advancing heartbeat.

The test identified the existing resident worker's heartbeat increment
instruction at address `0x00AFC8C0` (`0x25AD0001`, ADDIU +1), by exact
three-instruction signature in the linked adapter image. **This code had
already executed**: five baseline live heartbeat samples were
`[7, 36, 66, 95, 124]`. The external harness requested the normal
PCSX2 pause hotkey, observed PINE VM status 1, wrote **one four-byte
instruction** through the stock PINE connection (`0x25AD0002`, ADDIU +2),
and read the changed RAM word back. It then resumed through the normal
hotkey and observed VM status 0.

Twelve heartbeat samples after resume:
`[879, 931, 977, 1023, 1069, 1121, 1165, 1211, 1257, 1305, 1355, 1401]`.
All twelve were odd, consistent with increment-by-two in the existing
worker; the changed instruction word remained `0x25AD0002`. The same
running experimental guest subsequently handled one real native STATUS
callback and published a valid generation-bound ACK
(`generation=2051590537, returned_id=1, fault=0, event_state=0`).
The harness compared the **actual native 76-byte GT3 status block** to
the published test topology and it matched exactly. The known-good native
PFWE callback semantics therefore survived this local instruction change.

Finally, the external harness requested the normal F8 VM reset. Original
adapter RAM was erased, the guest generation and worker proof returned
zero, while the process and Unix socket inode remained unchanged. The
**committed** `ResidentNode._check(paused=False)` rejected the former
staged guest with `resident guest lost after VM reset or code change`.
The monitor's IPC client was then closed while PCSX2 was still alive.
The independent disposable harness subsequently cleaned up the emulator,
hub and Xvfb through the OS; all exited 0, with cgroup OOM/OOM-kill counters
unchanged at zero. The controlled trial created its success marker.

The result demonstrates **observable execution of a changed instruction
in one previously executing resident worker on the tested stock build**.
It does **not** prove the underlying mechanism of recompiler invalidation
or establish an atomic pause/execution transaction, cache coherency for
all EE code regions/invalidation modes, a trustworthy emulator reset
epoch, independent non-owning executable installation, or hot free.
PINE's pause-status check and direct host write remain non-atomic, and
the native adapter had originally been installed with *disposable
research safeguards* before this controlled code modification.
This is not authorization to switch on automatic direct writes.

Evidence:
- Exact test-only script `/tmp/gt3da38/live/da02-jit-live2.py`, SHA-256
  `f53a87084ac4546fcad0995c5aa29884b0591176084cffa56f22a27265d33212`.
- Full live log `/tmp/gt3da38/live/da02-jit-live2.log`, SHA-256
  `35481876fe9be1aa21119321f7ac16cf9d3aeaf4ac6c8df046c99581fc3cfc4c`.
- The earlier reset guard trial, SHA-256
  `dc712cf365a62eb912c024088941c4256dd70901b7c9152a029f91105804089f`.
- Focused guard regression (not a repeated full suite): nine resident-node
  tests passed, log SHA-256
  `ecaf0d19564ac1b26d834cd0eb5653ec62764f9ec9b824f863e5bd8c7fc5fda5`.

## Decision and next narrowly scoped milestone

**Proven:** same-process/same-socket reset destroys resident and old sessions must fault; patched retained-resident guard now does so in live testing. Stock built-in per-game patch reload gives a supported emulator-managed path to apply/reapply simple **data** patches without process ownership, and can explicitly restore simple data if requested. It does not automatically undo previous patches.

**Not proven:** unowned installation of the complete native adapter, atomic heap allocation/hook activation, general EE hot-code cache coherency and coherent atomic installation, trusted reset epoch (including reset/restore between snapshots), safe rejoin of pending callbacks, safe code deinstallation, or two-emulator native game link.

Recommended *research path*, not production policy: investigate a small, opt-in game-startup bootstrap through PCSX2's supported per-game patch loader, with a guest-executed allocator and generation/ack contract; evaluate already-running hot-attach separately. Require a native guest-owned quiescence/retirement and callback handoff before altering code. Stock PINE's pause snapshots and direct RAM writes cannot provide the missing exclusive execution contract. A narrowly scoped optional emulator-side extension may ultimately be necessary for arbitrary-time hot attachment, but **no custom PCSX2 build is being required** and no general installer has been enabled.

Keep PR #38 **draft**; do not merge/advertise independent writable attachment as complete.
