# GT3 persistent i.LINK hub roadmap

Current experimental managed launch supports 2–8 fixed local nodes. This is not an eight-racer claim, LAN support, or automatic attachment to unrelated running emulators. Earlier native multi-console experiments and synthetic eight-node frame exchange do not prove dynamic membership.

## Target behavior

Keep one local hub process running with eight logical slots. Discover only configured local endpoints, validate revision and stable VM identity, and show offline, detected, pending, ready, active or faulted states. Keep process ownership separate from discovery. Establish a new topology generation in a native lobby; permit admission/removal there after validation. During a race, hold membership stable unless a separately qualified native reset path exists. Queue newcomers for the next lobby. Departures must never leave an outstanding RPC waiting forever or reuse a stale completion for a different node.

## Required implementation and tests

- Separate long-lived hub from the disposable installation/session lifetime. Use stable endpoint identities and generation-tagged work; no arbitrary writes to a merely discovered process.
- Establish native topology-change behavior in both lobby and race, including bus reset, in-flight PFIS and callback invalidation, and stale worker rejection.
- Prove safe admission and removal with three peers then eight nodes; verify remaining clients recover or return safely to the lobby; check repeated join/leave, ID reuse, crashes and stale endpoints.
- Keep PINE local and preserve the existing fixed-membership path. Never advertise hot-plug until genuine game tests demonstrate it.

The current launcher stops all owned emulators on a peer failure because no safe dynamic detach or reattachment has been demonstrated. Ordinary in-game race exit/reentry with unchanged membership has already been observed.

## PH-01 foundation

The opt-in discovery and session-lease core is implemented; see [PH-01 implementation and limits](persistent-hub-ph01.md). This does not change the fixed-membership GT3 managed launcher.

## PH-02 discovery

Eight configurable local slots, bounded directory discovery, retry backoff and exact metadata matching are implemented. See [PH-02](persistent-hub-ph02.md). Stable process identities, automatic admission and native topology changes remain separate gates.

## PH-03 lifecycle foundation

Node generations, logical slot identity, Linux peer-process evidence and generation-bound session leases are implemented. See [PH-03](persistent-hub-ph03.md). Native same-process resets and writable automatic admission remain unqualified.

## PH-04 virtual topology foundation

The generation-scoped dynamic bus model is implemented and tested using the unchanged fixed GT3 RPC engine. Host-level transition notices invalidate pending and undrained work. Native topology resets and callback publication remain unqualified; the live launcher is still fixed-membership. See [PH-04](persistent-hub-ph04.md).

## PH-04A automatic protocol arbitration

The hub automatically selects and retains one registered protocol, rejects incompatible leases, and supports a cleanup-gated manual reset and timed empty-lock release. See [PH-04A](persistent-hub-ph04a.md). Native adapter admission and dynamic guest reset remain PH-05/06 work.

## PH-04B unified protocol identification

The existing Cobra EX/JP executable detector now feeds the shared hub arbitration layer. Fingerprint-derived identities are distinct from retail metadata and from each other; revision changes invalidate node observations. Automatic selection is read-only and explicit arcade session admission remains a separate integration gate. See [PH-04B](persistent-hub-ph04b.md).

## PH-05 initial managed admission

The explicit owner-thread GT3 cohort coordinator connects selected protocol identity and pinned hub leases to the unchanged managed installer. Two real stock PCSX2 instances were installed and polled, then disposed while the hub remained online. This is a fixed-cohort first step, not independent resident installation or live topology change. See [PH-05 initial integration and evidence](persistent-hub-ph05.md).

PH-05 continuation: separate fresh resident node records and one-time cohort attachment are implemented. Native worker readiness and i.LINK settings/control exchange were live-tested with two stock instances via the staged factory. Dynamic hub leases and native membership changes remain pending. See [PH-05 continuation](persistent-hub-ph05.md#ph-05-continuation--independent-fresh-resident-nodes).

## PH-05 staging leases and persistent managed launcher

Independent staged nodes transfer pinned leases into a fresh native cohort. The Linux `--gt3-hub` mode retains the hub across cohort disposal and new launches; the ordinary discovery CLI and older fixed launcher are unchanged. Native reattachment of already-run adapters remains unqualified.

## PH-05 retained fresh host transition

Three live disposable GT3 VMs changed a still-pristine resident host from 2 to 3 to 2 to 3 members with no reinstall or process restart. Native-used reattachment is deliberately rejected; the live paused settings probe retained completed guest PFIM lanes and old topology despite empty host queues. The research-only transition API is not yet a public hub membership operation. See [PH-05 evidence](persistent-hub-ph05.md).

## PH-05 native-used control-only transition

Three real owned GT3 VMs demonstrated native acknowledged 2 -> 3 -> 2 membership after initial native driver activation. The original two processes, pinned connections, request history and worker state were retained. The native status GUID/count/mask blocks acknowledged both changes, and the survivors returned to i.LINK settings with continuing PFIM traffic. This remains a research API at a pre-PFIS operator-confirmed boundary; public lease resizing, post-race migration and transport-loss reattachment are unqualified. See [PH-05 evidence](persistent-hub-ph05.md).

## PH-06 initial native phase evidence

Read-only phase tracking distinguishes pre-link candidates, control exchange, frame exchange and unresolved frame history. Existing live traces were replayed; every observation remains membership-locked. Automatic lobby recognition and public lease resizing are still open. See [PH-06](persistent-hub-ph06.md).

PH-06.01 screen audit: retained live captures and reduced telemetry checkpoints confirm overlapping native watches for Arcade and role settings, and frame exchange at both the grid and during driving. Added regression coverage; automatic lobby recognition remains open. See [screen correlation audit](persistent-hub-ph06.md#screen-correlation-audit--recorded-live-evidence).

PH-06.01B: identified the reference native PageManager page/lifecycle candidate and reproduced its menu label inventory in the original USA 1.10 CORE.GT3. This is static corroboration; live active-page identification remains open. See [PH-06.01B](persistent-hub-ph06.md#ph-0601b--independent-native-menu-indicator-candidates).

PH-06.01B live qualification: two owned GT3 v1.10 VMs confirmed mixed native menu states, Compete/Broadcast role confirmation, linked course/class/car selection, race entry and cancellation back to Arcade with the same resident host. Automatic classification/admission and post-race topology replacement remain open. See [live qualification](persistent-hub-ph06.md#ph-0601b-continuation--live-linked-role-confirmation-and-cancellation).

PH-06.01B diagnostic integration: native menu observations are classified per peer and combined with existing phase evidence through the active-cohort API. Recorded linked retry observations replayed successfully. Sampling integration, automatic authorization and post-race membership migration remain open. See [PH-06 integration](persistent-hub-ph06.md#ph-0601b-integration--native-menu-diagnostics).

PH-06.01C preflight: the persistent GT3 launcher now evaluates operator-confirmed native control-only membership eligibility with fresh stable Arcade observations, selected protocol/pinned leases, paused owned guests and native drain proof. This is non-writing, and membership remains locked pending atomic commit/resize support. See [PH-06 preflight](persistent-hub-ph06.md#ph-0601c--explicit-membership-authorization-preflight-2026-11-28).

PH-06.01D experimental native membership action: the disposable Linux GT3 hub now accepts explicitly confirmed, pre-PFIS `resize` after fresh paused Arcade samples and native drain proof. Simulated 2→3→2 lease transactions passed; live end-to-end hub resizing and subsequent native acknowledgements have not yet been qualified. See [PH-06](persistent-hub-ph06.md#ph-0601d--experimental-owner-thread-native-resize-transaction).

PH-06.01E / PH-05 controlled live qualification: original GT3 USA 1.10 successfully performed an operator-confirmed, native-acknowledged **2 → 3 → 2** persistent-hub transition. Original processes, pinned tokens and hub session survived both changes. The gate required paused native link-arming and independently retired PFIM traffic; automatic and post-PFIS migration remain open. See [live 2 → 3 → 2 qualification](gt3-live-232-qualification.md).

PH-06.02: the Linux GT3 managed launcher supports explicitly confirmed, one-shot queued topology changes. It waits for fresh paused native menu evidence and existing native drain proof, consumes its authorization once, and requires native acknowledgement. Default is idle; automatic discovery/staging and post-race changes are not qualified. See [queued membership](persistent-hub-ph06.md#ph-0602--operator-armed-queued-membership-one-shot).

PH-06.02 live queued qualification: a fresh original GT3 three-emulator test used the one-shot queued API to perform **2 → 3 → 2**, with stable paused native control evidence, mandatory drain, both topology acknowledgements, retained original processes and hub session, and no cleanup failure. Automatic discovery/staging and post-PFIS reentry remain unqualified. See [queued live qualification](gt3-queued-232-qualification.md).

PH-06.03 (partial): the Linux managed hub now supports explicitly allowed **auto-staging of owned GT3 processes** once a stable paused revision/lease is observed; the `race status` diagnostic tracks frame history, unverified result candidates and same-cohort menu return without unlocking post-PFIS resizing. Static `ResultLinkBattle` result probing needs live object/event qualification, and real second-race reentry remains unproven. See [PH-06.03 progress](gt3-ph06-03-progress.md).

PH-06.03 live auto-stage follow-up: two fresh original Linux GT3 consoles were independently discovered/paused and automatically staged under explicitly approved owned slots, with retained process identity and clean cleanup. The result observer and same-cohort reentry tracker remain diagnostic; completed race/results and next-race live proof are pending. See [live staging evidence](gt3-ph06-03-live-autostage.md).

## Optional cabinet group

The experimental Linux [GT3 Cabinet Manager](cabinet-manager-storage-and-gt3.md) supplies relocatable disposable profiles and media through `--cabinet-group PATH --disposable`. The existing explicit launch arguments remain supported. This does not change hub admission or bus behavior and requires separate live qualification.
