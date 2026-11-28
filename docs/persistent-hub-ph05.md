# PH-05 — Initial GT3 managed admission integration

## Scope

The new hub/gt3_admission.py bridges the PH-01–04B persistent hub to the existing ManagedGt3Installation. The coordinator is an opt-in owner-thread API for a trusted caller that launched independent disposable emulator processes. The ordinary discovery CLI and existing managed launcher are unchanged. Merely detecting GT3, even while paused, is not authorization to write or terminate a VM.

## Contract

- authorize(endpoint, process, explicitly_disposable=True) records the caller's process handle and observed PID/start-time/boot identity for a configured slot. The caller must own the process and disposable profile. Linux Unix peer credentials must correlate to that identity; TCP or unverified endpoints cannot pass admission.
- arm(endpoints) explicitly selects one cohort of 2 through the registered capacity (currently eight) owned nodes, tied to the current selected GT3 protocol generation. This is not a user-facing requirement to choose a game; it is an internal trusted-launcher operation. No automatic rearm occurs after reset, process replacement or an installation attempt.
- advance() runs after hub.tick() and waits until every armed node has the exact selected GT3 revision, verified process/connection evidence and paused status. The caller must ensure that the original game is initialized before i.LINK and that the pause remains continuous. The ready-for-preflight status is not a native preflight pass.
- The hub acquires exclusive generation-pinned session leases. On the following tick the driver independently rechecks the process, transport and paused metadata, then delegates native preflight, build, allocation and installation to the existing managed installer. Its original full-group preflight before the first write remains unchanged.
- snapshot() exposes unowned, waiting-discovery, ownership-unverified, waiting-protocol, waiting-pause, ready-for-preflight, reserved, installing, resident, worker-ready, faulted, cancelled and disposed status as applicable. Worker-ready is sourced from the existing host's per-node readiness report, not inferred from discovery. Installation is synchronous on the owner thread; intermediate states may be transient.
- A newcomer can be discovered or authorized independently but cannot enter the resident host. The active cohort is fixed. cancel() or the hub's cleanup-gated protocol reset ends the lease. Once an installation exists, disposal must confirm all owned cohort processes have exited and the installation is closed before the hub releases their leases. No hot-free or native memory restoration. Failed disposal quarantines the cohort and blocks protocol switching. A lease cancelled before installation does not terminate the unmodified VMs; their caller still owns them.
- The model does not yet use DynamicRpcBus for live native membership. Do not call a generic session driver on unowned or unqualified guests.

## Verification (2026-11-28)

Seven new focused tests passed: no install on mere detection, explicit consent, pause gating, newcomer exclusion, reservation/cancellation at every size 2–8, mismatched process rejection, pause loss before installation, reset invalidation and active disposal, failed disposal quarantine. The test installer is mocked; actual underlying installer regression tests also ran in the reconstructed checkout. The reconstructed suite passed 378/378 (371 prior plus seven), not the complete current-main checkout or integrated CI.

Live local smoke run: an initially empty HubManager discovered two stock Linux PCSX2 2.9.129 processes running original GT3 USA 1.10 in independently copied disposable profiles. Kernel peer PIDs matched both launched process handles (7286,7296). The first game selected polyphony.gt3.usa.1.10 automatically. A temporary X11 harness used read-only original-game watches to identify the pre-i.LINK boundary and sent the normal emulator pause input; the coordinator did not automate pause or inspect arbitrary guests. Both nodes reached the paused lease; the unchanged managed installer installed and attached the resident host. After emulator resume the host completed 335 polling cycles without a reported fault. No native i.LINK menu was entered: zero RPC requests, completions or callbacks; workers remained not ready. This is live installation and lease evidence, not live race or worker-ready qualification.

Cancellation completed with both emulator exit codes -9 (forced termination), both slots offline, no quarantine, hub open and cleanup_failed=False. The temporary harness subsequently threw an Xlib ConnectionClosedError while closing display clients after the X servers had exited, so its final success marker was not printed. All launched emulator and display processes were independently confirmed gone, and the temporary copied profiles were removed. Graceful emulator exit is unqualified.

Source blobs exercised: hub/gt3_admission.py 11ee5aa51194e01b158386688a76a5d712398808; tests/test_hub_gt3_admission.py 4328bf2ec23fd972464c3e1d542349107f1eb1ff; hub/manager.py d7fca56f445fed6ea3d159d8644064ec16954a65; managed_install.py 4564cb7a4fbc6301abd7c79e82f897cc5ba8a382; full_resident_host.py 851fd7319dfc87705ad6c685c0a27a6f1757810f; pine_go.py d37d9e80bf7bf174ead6fc29cfef8098d0511006. Live log SHA-256 2377661e9e1cb59998c198a3af3abed27d1353b509148050b20b63ef0c48ab02. Regression log SHA-256 eb64a8ff1286a6e5ed8ed91ef7dd215ab4fad8830914f75b74ce64b32a70d61f. No proprietary game or BIOS content committed.

## Remaining PH-05 work

Independent resident adapter lifetime, real worker-ready qualification via this path, public persistent managed launcher integration, native-safe mailbox drain/reattach, process generation and same-process reset guards, dynamic FullResidentHost membership and native topology transition qualification. Keep fixed-membership live sessions until these gates are satisfied. PH-06 lobby/race detection and native join/leave depend on this work.

## PH-05 continuation — independent fresh resident nodes

The new research/gt3/resident_nodes.py separates owned node preparation and staging from one-time fresh cohort attachment. ResidentNode retains its audited allocation/ELF/hook record and requires the exact owned Linux process identity, pinned PINE epoch and continuously paused pre-i.LINK guest. The caller owns the connection and must maintain continuous pause; sampled status does not prove that pause was uninterrupted. Before staging, the original anchors, boundary and hook inventory are rechecked. Before host attachment, the installed hooks, code bytes, native allocator markers, original pre-i.LINK watches and zeroed mailbox are verified. A failed verification invalidates the node; an unbound node can be disposed independently. A bound node must be disposed with its cohort. No hot free or guest rollback.

FreshResidentCohort accepts 2–8 distinct, freshly staged nodes and attaches the existing FullResidentHost once, without reinstalling them. StagedGt3Installation is an opt-in factory compatible with Gt3Admission; it preflights all selected nodes before first write and verifies the cohort before attachment. The default installer and public discovery-only CLI are unchanged. Independent staging is a trusted-caller API, not automatic per-slot staging or dynamic lease transfer in HubManager. The test of staging a third node alongside an active two-node cohort used simulated memory/processes only. Joining that third node to the active cohort is not supported. Reattaching an already-run guest, native mailbox drain and live topology resizing remain unqualified.

### Verification (2026-11-28)

Seven new tests passed; 385/385 in the reconstructed checkout, not a complete main checkout. Tests cover independent staging/disposal, one-time binding, isolated third-node staging, changed mailbox, process/epoch and pause rejection, group preflight before writes and cohort disposal after loss of generation. The existing installer and resident host remain unchanged.

Two live smoke runs used Gt3Admission(hub, factory=StagedGt3Installation), two stock Linux PCSX2 instances and the original GT3 USA 1.10 ISO per run. The first completed installation and 329 host polls after resume, then disposed both VMs. The second reached native i.LINK Battle Settings with distinct console IDs 2 and 1 through normal controller input. Final active host checkpoint: 5,836 polls, 2,095 PFIM requests and completions (1,067/1,028 per peer), 82 published callbacks, both native workers ready, heartbeats 13,751/13,530, native bus generation 2, zero PFIS requests and no reported host fault. This demonstrates worker readiness and native settings/control exchange, not linked racing or membership change. Both runs ended with both VMs forcibly terminated (-9), leases released, slots offline, hub still operational and cleanup_failed=False. Temporary X11 harnesses completed their cleanup. Graceful emulator shutdown remains unqualified.

Exercised Git blobs: pine_go.py 3fd2348951a90c7c636d297dbc99548d76a8a85a; research/gt3/resident_nodes.py c4d8169c55db057467e968f61d4da05b717503b5; tests/test_gt3_resident_nodes.py ddf1d807f2c761d08d849ae763a1f1d0d216dcfb. No game media, BIOS or screenshots committed.

Next PH-05 work: per-slot staging leases in the persistent hub, safe handoff of those leases, explicit persistent managed launcher integration, native-safe reattachment/drain and dynamic host membership qualification. PH-06 requires verified native lobby boundaries.


## PH-05 continuation — persistent staging lease handoff

The explicit Linux `--gt3-hub` launcher starts an empty HubManager with private Unix socket directories for 2–8 configured disposable profiles. It does not attach to external processes. Requires the same original GT3 ISO, distinct preconfigured PCSX2 profiles with PINE enabled, independent BIOS/memory cards and disabled patches, and explicit disposable ownership as the older managed launcher. Do not resume staged VMs until cohort attachment succeeds; never reset or load states in instrumented guests.

```sh
python pine_link.py --gt3-hub --pcsx2 /path/to/pcsx2 --iso /path/to/GT3.iso --profiles /path/to/profile-A /path/to/profile-B --disposable
```

The same entry point is available via `python -m hub.gt3_cli`. Enter commands in its terminal:

- `launch 1`, `launch 2`: start owned VMs in their configured slots.
- Boot each to its original initialized pre-i.LINK state, pause using the emulator pause control, and maintain continuous pause.
- `stage 1`, `stage 2`: reserve and independently verify/install the native adapter. Wait for status to show staged on both.
- `connect 1 2`: validate and transfer the existing pinned single-node leases into one fresh cohort. Wait for status to show COHORT resident before resuming the VMs; then enter i.LINK using native menus.
- `status`: selection, slots, stages and native host status.
- `end`: dispose the active native cohort (terminates all its owned VMs), preserving any other independently staged slots for a future fresh cohort.
- `stop N`: stop an independent staged or unleased owned VM. An active member cannot be removed alone.
- `stop all`: dispose all owned VMs while keeping the hub running.
- `reset`: cleanup-gated protocol reset; `quit` or Ctrl+C shuts down the launcher.

The transfer operation validates current source driver ownership, unique current node tokens, pinned connection epochs, matching selected protocol and absence of a pending reset or unconfirmed cleanup. It replaces the source session IDs atomically on the owner thread without invoking source disposal or opening a new transport. The new driver assumes cleanup for every transferred node. Only fresh, continuously paused staged nodes may be handed to a new FullResidentHost. This is not a native running-guest hot join. Source drivers and destination factory are trusted internal callers, not arbitrary plugin code.

### Verification

Seven new staging/launcher tests passed, covering transfer, stale-generation rejection, reset gating, loss of pause, cleanup quarantine, independent third-node staging and replacement cohort creation with a retained staged node. Reconstructed checkout: 392/392 tests passed. This is not full integrated main CI. A local CLI module smoke test accepted status and quit with zero emulators. The final end command was covered by the new coordinator test; the top-level main dispatch was not exercised in the reconstructed checkout.

A live API harness ran two owned stock Linux PCSX2 instances with the original GT3 ISO. Both were staged independently while paused, acquiring leases 1 and 2. These transferred into lease 3 retaining node generations and both connection epochs (4). The fresh native host attached and completed 1,063 post-resume polls with no reported fault. The harness did not enter i.LINK, so there were no RPC completions or native callbacks in this particular run. Both VMs were then disposed (exit -9), slots offline, hub open, cleanup_failed=False; harness final result True. Previous PH-05 live control exchange evidence remains valid. The live harness exercised the same staging and transfer path before addition of the independent end command; the final regression was rerun. No three-or-eight-VM live staging or native topology change was tested.

### Open native gates

PH-05 is not fully complete: safe reattachment of an already-run adapter, native mailbox drain/reset acknowledgement, and dynamic FullResidentHost membership with surviving participants still require native qualification. Do not present the fresh-cohort transfer as live hot-plug. Membership may be changed between fresh cohorts without restarting the hub, but existing bound VMs are terminated when ending their cohort. PH-06's verified native lobby boundaries are a prerequisite for safely retaining running guests across a topology change. The legacy discovery-only hub and fixed managed launcher remain available. No general automatic guest writes are enabled.
