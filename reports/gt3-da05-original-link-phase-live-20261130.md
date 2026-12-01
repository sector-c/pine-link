# GT3 DA05: original-game link progression, stock PCSX2, read-only

**Test date:** 2026-11-30 (Phoenix time; UTC execution may be Dec 1).

## Why this experiment

To support both start orders (PiNE.LINK first or GT3 first), determine when the original GT3 executable initializes its i.LINK services, rather than infer a stage from whether PINE can connect. We need to distinguish **game boot progress** from **PiNE.LINK adapter readiness**. This is not itself a replacement PDI1394.IRX.

## Disposable owned live test

- Stock unmodified PCSX2 **2.9.129 Linux**, one independently running original **GT3 USA v1.10**, original ISO SHA/loader already verified in DA04.
- Private disposable PCSX2 profile, private ISO copy, HostFS original-module loader redirect. Original PDI1394.IRX version 1.01, **not** a multiplayer replacement.
- No guest code or IOP module modified during this test. No PINE writes, no EE hot hooks, no debugger stop or PCSX2 process adoption.
- A separately created read-only pinned Unix PINE client sampled the original executable signature and known retail EE link globals and original SIF registration, twice per snapshot, under original process/socket identity.
- Game booted into ordinary startup without navigating menus; game was shut down by the test after 20.44 seconds. No multiplayer race was attempted.

## Direct live evidence

| Elapsed time | Original EE/SIF evidence | Conservative label |
|---|---|---|
| 2.2–3.8 s | Original GT3 executable anchor words not all present during unpack/bootstrap | not qualified yet (do not declare adapter failure) |
| **5.416 s** | GT3 static anchors verified; link driver pointer, sequence and SIF context still zero | **before-or-after-iop-init** |
| **8.630 s** | Original PFWE handler **0x0026E5C0** registered with service **0x45574650**; original EE magic **0xAC1DCAFE/0xDEADBEAF**; control PFIM and frame PFIS client addresses both nonzero | **sif-clients-bound** |
| **14.249 s** | Original global `g_link` at **0x00352CB8** became **0x0094D530**; `g_linkEnabled` at **0x00352CD8** remained zero; sequence remained zero | **link-object-created** |

The state transition is **directly observed on the running game**, independent of the ISO module load log. It supports an early-boot observer and eventual stage-aware late connection, but says nothing about whether a replacement IRX actually loaded or accepts a host handshake.

## New read-only implementation

`research/gt3/link_stage.py` reads **only fixed original revision addresses**, with executable anchors before/after, PINE status before/after, structural double samples and a pinned process/socket lease. The integration `HubManager.observe_gt3_link_stage(..., expected_token=...)` borrows the hub's existing PINE connection and returns only a diagnostic snapshot.

`Gt3StartupSupervisor` emits a new `game_phase` field in its normal `--gt3-startup-observe` output. It retains the separate existing state `adapter-not-ready` or `restart-required` when the actual adapter is missing; an original loaded PDI1394 module is never treated as a verified replacement. If a read fails, `game_phase=unverified`, with no write or process control.

Additional sequence tracking reports `frame-sequence-advanced` only when original observed sequence increments across two consecutive observations. That does **not** prove a race or permit changing native topology. Ambiguous structural observations and VM pause/reset remain untrusted. The original EE state does not establish which IOP module implementation is resident, savestate epoch, or that menu navigation is safe.

## Regression and remaining work

- Focused local observer/startup/HostFS checks: 31 passed.
- Local research-tree full regression: **1,161 tests, 17 skipped, 0 failures**. This is a local validation tree, not yet GitHub CI of the final merged main.
- The original IOP `PDI1394.IRX` has an export library `pdi1394` v1.01 and imports `ilink` v2.02 plus `loadcore`, `sifcmd`, `stdio`, `sysclib`, `thbase`, `thsemap`, `vblank`. Those ABI dependencies must be preserved or correctly emulated by a future IOP replacement.
- Crucial missing deliverable: the **actual compatible IOP-side host bridge/late-connect implementation**. Stock HostFS file operations make it plausible, but a simulated handshake and original EE state are not proof that real original GT3 can connect.
- Do not auto-publish PFIM/PFIS/PFWE frames, start sessions, install native hooks or claim post-race safety based on these diagnostics.

**Status: live game-state visibility confirmed; full independent IOP multiplayer adapter still unimplemented.**
