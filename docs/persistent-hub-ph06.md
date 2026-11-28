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
