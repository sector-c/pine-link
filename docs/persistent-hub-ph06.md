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

The original screenshots and both retained live logs were reopened and inspected. This is a retrospective correlation, not a fresh emulator run. Screen labels come from human inspection of the screenshots and the associated live reports, not from the tracker. See [PH-05 native-used transition](persistent-hub-ph05.md) and [managed driving report](../reports/gt3-managed-race-start-live.md). A sample's line numbers below refer to the two hashed logs above, counting from 1. Counts are per peer.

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
