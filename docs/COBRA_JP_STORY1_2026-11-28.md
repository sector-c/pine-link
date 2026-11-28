# JP cooperative Story 1 entry — 2026-11-28 UTC

**Stage 1 loading verified on both JP cabinets. Independent combat not yet verified.** Stock PCSX2X6 0.2.22 Linux, original scheduler, paused original game-layer relay with synthetic completion bits and manually restored Lady role bit. No mailbox replacement or forced selection/gameplay state.

| Trial | Accepted pairs | Initial counters | Final counters | Result |
|---|---:|---|---|---|
| v11 | 1000 | 1346/1346 | 2346/2346 | Native co-op selection; NORMAL/EXTREME menu |
| v12 | 158 | 2346/2346 | 2504/2504 | Direct restore input not verified |
| v13 | 1800 | 2346/2346 | 4146/4146 | Full-device-init restore; NORMAL, tutorial, native 0x600 |
| v14 | 77 | 4146/4146 | 4223/4223 | Strict step observation stopped during loading |
| v15 | 641 | 4146/4146 | 4787/4787 | Story 1 Area 1 title and opening cinematic on both |

All 3676 accepted pairs (7352 receipt checks) had source hashes independently rechecked. v12 and v14 are replayed branches, not additive unique gameplay progression. v15 state 0x600 throughout; source counters stayed aligned. Checkpoint 600 at 4746/4746. Counters are not serialized emulator frames.

## Discriminating findings
- v11 applied Lady role bit after 260 pairs as in historical EX; red menu warning persisted despite eligibility flag being set. Native gun selection of the right-hand panel advanced both into co-op branch; saved game cooperative flag 1 on both. No claim delayed assignment is necessary.
- v12 directly restored state without full input-device init; aim not responding. v13 loaded after full boot and native NORMAL selection worked.
- Tutorial pause was caused by test key B mapped to JVS P1_Button1 triggering original native pause toggle. Timer froze at 351, native pause level 3. Native toggle off and repeated trigger edges resumed and exited tutorial. Both game contexts reached state 0x600 without forced gameplay-state writes.
- v14 strict GUI advance observation aborted; v15 bounded pending-only advances (no republish, native +1 required on both) passed load. Exact serialized frame alignment not proven.
- Both v15 screens showed STORY 1 Shadow of Casino Tower AREA 1, then same opening cinematic. No independent combat/score/damage demonstration in JP yet.

Private evidence archive CTA-JP-Reference-Checkpoints-v005.zip (127442932 bytes), SHA256 435db1e6040f55a9378d2557f6bdb9cee9d737c30163583bb59d9f346a573b48. 31 payload members hash-verified after reopening. Includes paired difficulty, tutorial exit, story title and cinematic checkpoints, screenshots, traces and local experimental harnesses. Not committed to repository. Local baseline regression suite 178/178; temporary research guard and latest merged main not qualified. All trial emulators stopped; original assets unchanged against inventory (rehash performed before v15). No production registration, release or merge. Next gate: restore cinematic pair after full device initialization, verify independent native combat on both cabinets, then remove stepping dependency incrementally.