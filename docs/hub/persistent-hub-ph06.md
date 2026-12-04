# PH-06.01 — Conservative native phase evidence

Initial implementation, not qualified automatic lobby detection. hub/gt3_phase.py consumes already collected host status and native watch snapshots in peer order, with no guest, host or lease mutation. One tracker is scoped to one continuously observed cohort. The caller is responsible for collecting coherent observations. The live launcher is unchanged.

The earlier live traces show session_state zero during both control-only sessions and frame exchange; neither that field alone nor silence is a valid lobby predicate.

| Phase | Meaning |
| --- | --- |
| pre-link-candidate | Initialized driver, no observed control or frame history, zero link count/mask/sequence |
| control-only | Ready workers, matching native count/mask, control requests on all peers, no observed frame history |
| frame-exchange | Consecutive same-generation samples with matching topology, ready workers and increasing PFIS requests on every peer, positive native sequences |
| frame-history | Prior frame/sequence evidence, current exact screen unresolved |
| unknown | Missing/malformed evidence, discontinuity, initialization or readiness problem, or frame errors |

Every observation remains membership-locked. Control and frame history are latched for the tracker lifetime. Topology changes reset consecutive-sample continuity and do not clear frame history. These labels describe transport evidence, not a verified screen or authorization. Stable-sample counts do not prove an atomic game state. In particular frame exchange is not proof of driving, and quiet frame history is not proof of results or lobby return.

## Verification (2026-11-28)

Ten focused tests and 412/412 tests in the reconstructed checkout passed; not a complete integrated main checkout. An intermediate continuity change failed one test and was corrected before the final run.

Offline replay of existing live logs paired each POLL status with the next WATCH/WATCHES row group (non-atomic samples). The three-node PH-05 native-used transition trace yielded 25 pre-link candidates, 74 control-only, and 45 unknown observations. The earlier managed race trace yielded 25 pre-link candidates, 51 control-only, 45 frame-exchange and 81 frame-history observations. All 346 observations retained the membership lock. This is replay, not a new live emulator test or a screen-by-screen accuracy measurement.

Source log SHA-256:
- PH05-native-used-transition.log: 54b85167d1cf7e76a75b27b4fa7f5be128834cdffe7c68aec785753e6e90c6e9
- GT3-managed-race-verification.log: a1fc0ddbbc505e6485803911e435076efb1bc11257244eb3e7dfaac38af84cd5

## Next gate

PH-06.01 remains open for live screen-correlated lobby evidence. PH-06.02–04 require independent native role/selection/grid/race/results evidence. Integrate verified observations into the persistent launcher, then qualify the PH-05 lease resize and native acknowledgement end-to-end. No automatic admission, migration after PFIS history, lost-transport reattachment or mid-race joining is enabled by this change.

## Screen correlation audit — recorded live evidence

The original screenshots and both retained live logs were reopened and inspected. This is a retrospective correlation, not a fresh emulator run. Screen labels come from human inspection of the screenshots and the associated live reports, not from the tracker. See [PH-05 native-used transition](persistent-hub-ph05.md) and [managed driving report](../../reports/gt3-managed-race-start-live.md). A sample's line numbers below refer to the two hashed logs above, counting from 1. Counts are per peer.

| Observed screen | Log lines (POLL/WATCH) | Generation | PFIM requests | PFIS requests | Native sequence | Count/mask | Tracker |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Arcade, two peers before expansion (operator report and boundary audit) | PH05 66–69 | 2 | 2/2 | 0/0 | 0/0 | 2/3 | control-only |
| Arcade, three peers after acknowledgement (stage-associated screenshot) | PH05 167–174 | 4 | 2/2/2 | 0/0/0 | 0/0/0 | 3/7 | control-only |
| i.LINK Battle Settings, two peers (final capture) | PH05 310–311 | 5 | 3407/3404 | 0/0 | 0/0 | 2/3 | control-only |
| Compete driving at 35 mph / Broadcast camera (report-correlated checkpoint) | race 222–223 | 2 | 1229/671 | 978/977 | 978/977 | 2/3 | frame-exchange |
| Compete/Compete grid, zero speed (final capture) | race 422–423 | 3 | 3082/3021 | 1874/1873 | 131/130 | 2/3 | frame-exchange |

All rows have session_state zero, initialized drivers, all workers ready, and zero PFIS failure/future/cancelled replies. For the two-node Arcade and two-node settings checkpoints the native watch values are identical. Between the sampled Arcade checkpoints PFIM request totals stay constant; between settings checkpoints 308–311 each peer adds 66 PFIM requests. This is a useful correlation in this run, not a proof of a universally valid idle or rate threshold. A quiet or paused role screen must not be treated as Arcade. The grid and driving examples also share the same transport class: advancing PFIS does not prove racing has begun.

The first Arcade label comes from the operator report and adjacent audit, not a uniquely time-stamped two-node screenshot. Three-node Arcade is stage-associated, not an exact screenshot-to-poll timestamp. Final captures were emitted after telemetry by the original harness, not atomically; the driving checkpoint is aligned by the report's exact 978/977 frame completions. Do not claim pixel-exact alignment. The earlier course/car navigation is documented but its screenshots and separately labeled samples are not retained here; no race selection/results predicate can be qualified from these records.

Screenshot evidence retained outside Git, SHA-256:
- PH05-native-three-node-ack.png: 3c3bcf7027af7556f37c1b752e0c349ad110e9234d3dfac90d593715248996cc
- PH05-native-reentry-after-resize.png: ca963d890d432edc5ef421fe36e275cbfb038e09faa1c80f02164ca8aa251c90
- GT3-managed-driving-broadcast.png: b639a944b9a4cec8172492a689492822d3d462eb15818ddd0ef13cf1ded1ce04
- GT3-managed-two-driver-grid.png: b6caea05b00b0f27092c79ca1aa31edf0cb8caedca24f7d66b985017ada0e298

Added tests/test_gt3_screen_correlation.py using reduced, labeled checkpoints, with the nonzero driver pointer normalized to 1. All three new tests passed; reconstructed checkout regression 415/415 passed. Initial test command was run outside the checkout and corrected. This is not full integrated main CI. No production tracker, live launcher, or membership policy changed.

Conclusion: current native watches cannot distinguish the observed Arcade and role settings states; the transport tracker appropriately reports control-only for both. PH-06.01 retrospective audit is complete, but automatic lobby recognition remains open. Next live collection needs individually labeled, time-stamped, per-peer samples across Arcade, waiting, role settings, role confirmation, course and car selection, grid, active race, results and return. Include quiet, paused, and mixed-screen negative cases, repeat entry/exit, and confirm the distinguishing observation on a fresh run before any membership unlock. Retain operator confirmation and existing native drain/acknowledgement checks. No live join or post-race qualification in this change.

## PH-06.01B — Independent native menu indicator candidates

Static identification checkpoint, 2026-11-28. The public reference decompilation (a different revision, not a verified USA 1.10 runtime layout) describes an ArcadeControl object owning a PageManager. The framework records currentPage separately from link transport state; the Arcade flows assign distinct page names. PageManager::setPage copies the name before checking whether the page exists, startPage clears exited before checking the current page/layout, closeAndExit sets exited, and finalize clears current layout references. The name is consequently not proof that a page is active. The controller is scoped to the arcade menu invocation. A valid observation must establish current controller lifetime, actual page activation and absence of a transition, and must not reuse stale names after teardown. The i.LINK countdown and play/live choice are useful secondary evidence, not a universal menu-state indicator.

Read-only static verification of the original supplied USA v1.10 ISO: extracted CORE.GT3, SYSTEM.CNF and PBPX_955.03 locally; boot revision 1.10, bootstrap word XOR 8AA991B0, CORE SHA-256 fdcea2aa43231873592adee0fb96499f2e40979e0269191af1eafcf95da12b0b, embedded signature consistency check passed, load image 2,437,603 bytes. The new standalone verifier tools/verify_gt3_menu_labels.py checks that exact file and reproduces the following NUL-terminated literal counts. The embedded key check is consistency, not independent publisher authentication.

| Literal | Occurrences | Reference meaning |
| --- | ---: | --- |
| ar/top | 2 | Arcade main page |
| ar/connect | 2 | i.LINK role settings |
| ar/wait_other | 2 | Waiting/synchronization |
| ar/select_course | 1 | Course selection |
| ar/select_class | 1 | Class selection |
| ar/select_car | 1 | Car selection |
| ar/select_car_2p | 1 | Two-player car selection |
| menu/arcade.mbl | 1 | Arcade menu resource |
| i_link_play | 2 | Compete choice |
| i_link_live | 2 | Broadcast choice |

These literal matches corroborate the reference terminology, not runtime object locations or screen transitions. The proposed ar/wait_sync name was absent; the selection exchange screen remains unresolved. No runtime field or automatic lobby predicate is qualified. Do not treat any page name, even ar/top, as permission to change topology. The PH-05 drain, process ownership and acknowledgement gates remain separate.

Reference source inspected (blob IDs for reproducibility):
- [ArcadeControl definition](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/include/game/menu/arcade/T010_arcade_control.h), 24b2ad90340a547cb21e7f46d8e98b1879d2baf7
- [ArcadeControl flows](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/game/menu/arcade/T010_arcade_control.cpp), 8b86eadef55152ebfa3179c0c1c32a9b1dbbe0bc
- [i.LINK pages](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/game/menu/arcade/T013_arcade_ilink.cpp), f0ed813d7d78fff692a4d192277b4825c8148045
- [PageManager declaration](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/include/game/menu/framework/T211_page_manager.h), 7dc03b0ff2637a42081b198379ec97ebf467e6cd
- [PageManager lifecycle](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/game/menu/framework/T211_page_manager.cpp), 2c4f08119210c09a59e48421584b8f8a1e05b1f3

Reproduce with a private extracted original file: python tools/verify_gt3_menu_labels.py /path/to/CORE.GT3. Three new offline tests passed (literal inventory, prefix collision, wrong file rejection); reconstructed checkout 418/418 passed. No new emulator run, runtime field acquisition or full integrated main CI in this checkpoint. No third-party source, game media or firmware committed. Next qualification requires independently observed active page lifetime and per-peer screen-correlated live evidence, including mixed screens, repeated entry/exit, failed page starts and teardown. Keep every membership decision locked until that qualification.

## PH-06.01B continuation — live linked role confirmation and cancellation

2026-11-28. Fresh two-console test with stock Linux PCSX2 2.9.129, original GT3 USA 1.10 (PBPX-95503, CRC 8AA991B0), copied disposable profiles and the existing managed installer in the reconstructed checkout. Both processes (16326 and 16336) were paused for the existing installer, then resumed. The candidate menu observation remained read-only; normal X11 controller input drove all navigation. No direct game-state changes were used to manufacture menu transitions. The test did not exercise the public persistent launcher.

| Observed checkpoint | Console 2 | Console 1 | Native sequence |
| --- | --- | --- | --- |
| Initial Arcade | ar/top | ar/top | 0/0 |
| i.LINK initialization | ar/top, decided | ar/top, decided | 0/0 |
| Mixed active menus | ar/top, not decided | ar/connect | 0/0 |
| Battle Settings | ar/connect | ar/connect | 0/0 |
| Confirmed mixed roles | ar/wait_other | ar/select_course | 0/0 |
| Class selection | ar/wait_other | ar/select_class | 0/0 |
| Car selection | ar/wait_other | ar/select_car | 0/0 |
| Race | no active page | no active page | advancing |
| Course selection after race exit | ar/wait_other | ar/select_course | 2042/2042 |
| Cancellation to Arcade | ar/top, not decided | ar/top, not decided | 2042/2042 |

After initial entry attempts, separate controller input allowed the resident host to keep polling while keys were held. Both linked settings screens advanced; the native driver/spectator screens confirmed Compete/Broadcast. The test selected Super Speedway and Altezza RS200, reached the native race HUD and spectator camera, and observed advancing sequences. Simultaneous normal Start input on both consoles ended race activity; the driving console's Triangle input from course selection returned both to Arcade. Both workers remained ready; the original processes and host were retained throughout. The initial attempt to cancel at car selection did not advance, and direct cancellation from the role settings screen was not separately qualified. This is an intentional race exit, not a completed race/results test.

Important observations: ar/top can persist during i.LINK initialization with decided=1, and owner references can persist even after the active layout and page name are cleared. During post-race return, a brief sample lacked an active page even while the course screen appeared; later samples matched both course/waiting screens. Both stable returned Arcade samples had exited=0, decided=0, nonzero layout, native count/mask 2/3 and sequence 2042. Neither zero sequence nor an owner reference alone is a valid lobby requirement. These are sequential sampled observations, not atomic screenshots. The candidate still needs an independently validated lifetime/identity guard before automatic membership authorization; native drain, acknowledgements and post-PFIS migration are separate gates.

Cleanup confirmed all guest processes exited, host detached only after disposal, no native hot free, VM exits -9, X servers 0. No reported host exception. The test log did not collect complete RPC completion/error totals. No new code or regression suite was run in this checkpoint; no automatic membership change was enabled. Evidence is retained outside Git in PH06-linked-retry/ (test.log, pair-mixed-active.png, pair-settings.png, pair-confirmed.png, pair-class.png, pair-car.png, pair-race.png, pair-postrace-course.png, pair-return-arcade.png). Log SHA-256: 575534cf83529553b1b724be1fd8e76047532c01ff7eed810b6803b35c65b184.

Live menu identification, mixed-console role confirmation, linked course/class/car selection and race-exit-to-Arcade correlation are now demonstrated for this restricted original-revision test. PH-06.01 implementation integration and PH-05 closure still require a fail-closed production classifier and end-to-end persistent hub membership transition; post-race native topology migration has not been demonstrated.

## PH-06.01B integration — native menu diagnostics

hub/gt3_menu.py classifies the supplied observation records from the verified original USA 1.10 revision. Individual peer states and aggregate mixed/unknown/Arcade-candidate labels are independent of transport history. A pending decision on ar/top or an exited page is a transition, not an active Arcade page. A retained owner with empty page and null layout is no-active-page, not proof of a race. Role settings and the observed selection pages remain distinct even with a decided flag. Unknown pages or inconsistent metadata fail closed. No-active-page cannot distinguish grid, racing, title or results alone. Neither a nonzero reference nor a matching revision independently verifies object lifetime.

The existing PhaseTracker gains observe_native(), combining supplied menu and watch records with current host status. Gt3Staging.observe_menu(session, rows) is an owner-thread diagnostic API limited to a current resident cohort with valid leases. The caller supplies contemporaneous records in cohort order; freshness and object lifetime are not proven by the API. Frame history is preserved across cancellation. Every result remains membership-locked, including unanimous Arcade candidates. No new memory sampling, guest modification, lease resizing, automatic admission, or public CLI command was introduced. The diagnostic integration does not replace the PH-05 native drain and acknowledgement gates.

Replayed the original linked retry log (SHA-256 575534cf83529553b1b724be1fd8e76047532c01ff7eed810b6803b35c65b184): 286 two-peer records (OBS and CAPTURE), including 15 named capture records with the final return capture repeated. Aggregate counts: 33 Arcade-candidate, 41 role-settings, 37 transition, 85 mixed, 90 no-active-page. All remained locked. Initial and returned Arcade, mixed waiting/course/class/car, race menu teardown and the pending decision on ar/top matched the recorded labels. This is replay rather than a new emulator session; the records do not contain complete host status, so combined transport/lease checks were tested separately with simulated inputs. Seven new tests passed; reconstructed checkout 425/425 passed, not complete main CI. The existing evidence demonstrates diagnostic classification, not automatic authorization. Next: qualify an independently validated live sampling path and end-to-end persistent membership transition.

## PH-06.01C — Explicit membership authorization preflight (2026-11-28)

Added hub/gt3_membership.py: an owner-thread, **non-writing** policy gate using the resident cohort's pinned session and exact selected GT3 revision. The persistent GT3 launcher now accepts `check N N...`, which prints a preflight decision and **never performs the resize**. No implicit authorizations or post-race exceptions. A successful decision is time-local evidence, not a reusable capability or atomic transition.

All these conditions are required:

- Explicit operator confirmation, open hub, no reset pending, no quarantine/uncertain cleanup and exact selected original GT3 USA 1.10.
- Target has 2–8 distinct configured slots, changes the cohort and retains an existing member. Additions must already be independently owned, staged, pinned, paused, source-lease validated and fresh.
- Every existing peer has a matching token, process identity, pinned connection and **currently paused** emulator. Host/lease peer ordering must match.
- No previous unacknowledged native RESET/STATUS transition.
- At least two **distinct, uninterrupted, recent, paused-VM** all-Arcade menu samples from the active cohort. Mixed screens, pending decisions, stale samples, sampling failures and topology changes reset stability. The transport tracker must remain valid.
- No PFIS/frame history, including after a return to Arcade. Post-race membership migration is not qualified.
- The existing read-only native control-only drain preflight (`_check_used`) must succeed, including worker readiness, native status block, retired PFIM history, idle queues and exact installed topology. A missing proof fails closed.

The preflight result includes the current session, proposed peer ordering, node tokens and protocol/topology generation so a future atomic native/lease transition can revalidate them. It always reports `membership_locked=True`; `eligible=True` does not update the native host or hub session, and cannot authorize writes automatically. Callers must not treat the result as a long-lived ticket.

The policy's positive 2-to-3 case and negative cases were tested with mock process/client/host evidence; the actual native preflight remains independently covered by its existing compiled-guest unit tests and previous native live evidence. Ten new membership tests and two new monitor continuity/pause tests passed. Full reconstructed checkout: 448/448 tests passed. This was not full integrated main CI and not a new three-console live resize. No live topology change was attempted in this work. PH-05 closure still requires a separate atomic lease-transfer/native-commit mechanism, real 2→3→2 operation through the persistent launcher and positive acknowledgement on every surviving peer. Until then the current `connect` command remains fresh-cohort-only and `check` is diagnostic only.

## PH-06.01D — Experimental owner-thread native resize transaction

The PH-06 membership preflight is now consumed by `Gt3Staging.resize(..., operator_confirmed=True)` in the explicit disposable Linux managed launcher. The UI command is `resize N N... CONFIRM`. This **is an actual native rebind request**, distinct from `check N N...`, which remains read-only. There is no background automatic admission.

Before a resize, all selected current consoles must be paused at verified Arcade menu pages and the target's new consoles must be independently staged and paused. The existing policy requires two fresh paused samples, exact revision/process/lease tokens, no frame history, no unresolved native acknowledgement and a passing native control-only drain. The original `rebind_lobby` independently rechecks the actual guest adapter and native status, rebuilds the native RpcBus and queues genuine RESET/STATUS callbacks. The host object and surviving guest adapters remain resident; retired instrumented VMs are terminated before lease release. `HubManager.commit_cohort_resize` then atomically reassigns pinned staged leases into the same running session ID, closes/unpins retired endpoints and leaves the long-lived hub process alive. It checks current tokens, the selected managed GT3 protocol, process exit and the staged source ownership again.

A native transition remains *pending* until every guest acknowledges the fresh STATUS/GUID/count/mask and worker heartbeat. Operator must resume the surviving consoles; if acknowledgement fails or the lease transfer becomes uncertain, the owned active/staged group is disposed. This does not authorize automatic VM pause, arbitrary transport loss recovery, native hot-free, post-PFIS reentry or mid-race hot-plug.

Simulated end-to-end lease tests exercise a 2 → 3 → 2 transition preserving surviving tokens and removing the retired node. Separate tests force native rebind failure and failure after native swap but before lease commit: owned VMs are disposed, not left in inconsistent ownership. Three additional tests plus a launcher confirmation command regression passed; reconstructed checkout 451/451 tests passed, including compiled native adapter tests. This is **not** proof that the newly integrated hub resize works in a three-PCSX2 live session. The earlier three-VM live native acknowledgement used the research host directly and did not exercise the new hub lease transaction. PH-05 remains open for the genuine live 2 → 3 → 2 run, repeatability, and verified survivor callbacks after an acknowledged transition.

The `resize` command is experimental and destructive in a failure scenario: only use disposable processes owned by this launcher. Run `check` first to inspect exact reasons for rejection. A successful check is not a durable authorization: `resize` reruns every gate before native mutation. Observe the acknowledgement status before continuing.

## PH-06.01E live integrated membership qualification

Fresh three-PCSX2 testing confirmed the paused, narrow ar/top with decided=1 link-arming state and mandatory native drain proof. The real persistent hub retained one session and original survivor tokens through **2 → 3 → 2**, and every surviving native worker acknowledged each new topology. Before shrinking, each peer had native PFIM requests/completions 2/2 and PFIS 0. The reconstructed regression suite passed 456/456 tests. Post-race and automatic topology admission remain unqualified. See [full live evidence and scope](../games/gran-turismo-3/research/gt3-live-232-qualification.md).

## PH-06.02 — Operator-armed queued membership (one-shot)

`hub/gt3_auto.py` provides a bounded one-shot queue for the Linux disposable GT3 persistent launcher. An operator explicitly selects the exact target slots with `queue N N... CONFIRM`; `queue status` and `queue cancel` inspect/cancel it. The queue is idle by default and **never automatically discovers, stages, or adopts emulators**. No native game writes happen when a change is queued. `hub.tick()` drives the current cohort; only the owner-thread queue service afterward can consider the pending request.

The request captures the original session identity, selected protocol generation, old lease tokens, exact target order, and the individual source sessions/tokens of staged additions. It expires after ten minutes. A changed generation, lost lease, replaced session or staged source, fault, reset, cancellation or observed PFIS frame history permanently invalidates the request. The request waits through role settings, transitions, unpaused screens, missing repeated menu observations and unretired control traffic. It cannot use a stale menu snapshot. When a qualifying paused Arcade or narrowly qualified link-arming boundary appears, `MembershipPolicy.check` independently verifies current identity, process ownership, leases, worker state and native PFIM drain. `Gt3Staging.resize` **reruns** the policy and native proof immediately before modifying the bus/lease.

The request is consumed *before* the irreversible native call: no automatic retry after failure. After a native rebind it awaits the original transition object's RESET/STATUS acknowledgement and verified current lease; no second request/cancel is allowed until acknowledgement or failure. Unconfirmed native ACK at deadline or changed acknowledgement ownership attempts to dispose the owned cohort. Normal resume/menu navigation remains the operator's job, and no post-PFIS/mid-race hot plug has been enabled.

**Verification:** 19 new one-shot queue tests exercise fake-cohort 2→3→2, confirmation, fresh evidence, missing stages, cancellation, PFIS rejection, expired observations, changed generations, unreti​​red PFIM, one-shot no-retry, native ACK, ownership loss and bounded disposal. Full reconstructed Linux checkout: **475/475 tests passed**, logged in the conversation evidence `PH06-queued-admission-regression.log`. A **fresh three-emulator live test of the one-shot queued API now also passed 2→3→2**, with native acknowledgement after both changes, retained survivor processes/tokens and a persistent hub session. The initial queued growth remained in `waiting` until real paused/native-drained control evidence; after safe admission it entered `awaiting_ack` and then `acknowledged`. All three workers subsequently completed PFIM 2/2 with PFIS 0; the queued shrink was independently drained and acknowledged. The precise evidence is in [PH-06.02 queued live qualification](../games/gran-turismo-3/research/gt3-queued-232-qualification.md). This is not yet automatic arrival discovery, hands-free lobby navigation, post-race reentry, full race/results, or product-ready unattended operation.

## PH-06.03 — Owned-player auto-stage and post-frame race lifecycle (partial)

Added **opt-in** owner-thread staging of specifically approved, launcher-owned GT3 slots, with `autostage N... CONFIRM`, `autostage status` and `autostage cancel`. The existing HubManager still discovers the original-revision protocol and process/transport generation; two consistent paused observations are required before the preexisting `Gt3Staging.stage()` checks run exactly once. Auto-stage never launches, pauses, acquires an external process, joins a native cohort or performs a topology resize. The operator must still explicitly arm a separate `queue N... CONFIRM` request for a later membership change. Missing owned processes may be watched until expiry, while identity changes, failed stage attempts and hub cleanup uncertainty fail closed.

Added `RaceCycleTracker`, exposed as `race status`. It retains PFIS history, reports frame exchange and a stable post-frame return to course/Arcade menus only on distinct fresh samples without new frame traffic. A menu return **does not mean the race finished**; this signal is only a same-cohort *manual next-race candidate*, not native admission or automatic input. The post-PFIS membership lock is unchanged. Unknown/expired evidence, new frame traffic or topology change revoke any return candidate.

Static GT3 research identifies `ResultLinkBattle` (T191), first-goal flag, result-board timer and a separate `RACE_EVENT_END`. A research-only, caller-addressed read-only candidate probe was added; the dynamic object address/vtable and independent event signal still need live qualification. It never claims a completed race or grants authorization.

**Verification:** reconstructed Linux suite **503/503** passing (baseline 475), 28 new tests including an integrated post-PFIS lock test. Historical live menu-only replay: 271 observations, 6 mixed wait/course and 11 Arcade with old sequence 2042; host PFIS counters/results event are not in that log. **No new live three-PCSX2 auto-stage or completed race was performed** for this checkpoint. The prior native queued 2→3→2 test remains valid for PH-06.02 only. See [progress report](../games/gran-turismo-3/research/gt3-ph06-03-progress.md).

### PH-06.03 live owned auto-stage follow-up

A fresh two-console Linux PCSX2 run subsequently **passed the new owner-thread auto-stage Python API**. Both independently authorized GT3 USA v1.10 processes were discovered by HubManager, the exact protocol was selected, the original VMs were paused with normal emulator input, and the auto-stager initiated two independent pinned native staging leases without any explicit `staging.stage()` call from the harness. Cleanup confirmed both VMs exited and the hub had no cleanup failure. This qualifies auto-stage for **approved, already-owned paused consoles only**; automatic launching/pausing, external process adoption, multi-player race/results and post-PFIS reentry remain outside scope. See [live verification](../games/gran-turismo-3/research/gt3-ph06-03-live-autostage.md).
