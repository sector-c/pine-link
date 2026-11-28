# Cobra original frame relay qualification checkpoint

2026-11-28 UTC. **JP original-parser packet exchange verified; cooperative gameplay and release qualification still open.**

Reference: EXP-LINK-003 and EXP-LINK-004 demonstrated actual EX Story 1 combat, independent scores 500/500, 199/199 classified remote control matches, 8266/8266 native ACK/sequence comparisons, and paired saved frames differing by two. Their private v002/v003 checkpoint archives are not available in the current workspace. No new gameplay claim is based solely on mode 3.

## Implementation

Extend the original paused FrameRelay to an explicit JP research profile while retaining EX as default. Use revision-specific framing and data map, require the original scheduler region hash, normalized distinct endpoints, paused status, native receipt checks, bounded pending-only stepping and failure latch. The mailbox prototype is not used. No executable instruction patches. The trials prepare separate SRAM copies and explicitly set the missing Lady role bit on the paused disposable PCB2 VM; transport completion flags are synthetic. This is not native hardware emulation or automatic role initialization.

Exact tested engine blob a3dbde13da3813d9ab5a2e116011b6d43abec2d2 and six new tests blob 115d8d38644da0e6dfba8592238da7fece66c8e1 match remote. Complete local feature test suite 178/178 passed, rerun after the final live trial.

## Live evidence

Stock PCSX2X6 0.2.22 Linux, two local isolated profiles, original dongles, separate prepared SRAM, shared read-only CHD. No save states. Explicit F10 frame stepping. Native source counters, not serialized VSync frame counts.

| Trial | Accepted paired exchanges | Initial counters | Final counters | Mode 3 first observed | Disposition |
|---|---:|---|---|---:|---|
| EX initial control (prior engine) | 61 | 39/7 | 100/68 | 32 | Driver lost pause guarantee; aborted |
| JP reduced-resource (revised engine) | 84 | 6/61 | 90/145 | 32 | Bounded run incomplete; terminal diagnostic log overwritten by duplicate launch |
| JP late-boot matched (revised engine) | 100 | 1347/1347 | 1447/1447 | 32 | All planned exchanges completed, both VMs exited 0 |

All 490 completed directional receive checks passed in the relay; all RX headers consumed, native counters advanced one per accepted exchange. JP explicit receipt traces rechecked offline: 368/368 ACK/expected comparisons, 184 expected and 184 previous-sequence observations, no other. EX prior trace lacks explicit peer receipt fields; its accepted rows imply the original in-engine check passed, not an independent offline reconstruction. Late-boot JP maintained zero observed packet-counter skew, identical final screenshot hashes (Sofdec/ADX startup screen, not gameplay). Both ACJV::START and GunCon2 log evidence observed; FMV-started marker not observed. No coin, pedal or trigger gameplay test in these trials.

Trace SHA-256:
- EX: 9db56ae6463c66a90f0155b0f55d899ee68d532bf0c414095212b7f5c83868c6
- JP early: 8b311b1c24f2177f6e38da4f37b35b429489f3d39d34fd2f82819a1f76ea338c
- JP late: f3244d43001fd0f77ac9af7a74d95890d717ad742079ac0d34b3e38bae53ceab

The headless display authorization and a boot timeout interrupted earlier attempts. The 4 GiB cgroup recorded OOM events, but exact attribution of earlier exits is unverified. Reduced software renderer thread count/texture preloading, fresh BIOS copies and aligned late boot were used in the successful trial. The improved harness checks stable pause and pending-only advancement; GUI hotkey timing remains a limitation. Matching packet counters does not establish exact simulation lockstep.

## Input source correction

Supplied PCSX2X6 ACJV.cpp mapping for NM00021 uses JVS_BTN_3 for pedal, JVS_BTN_LEFT for trigger, no dedicated game-specific JVS start mapping. guncon2.cpp maps USB GunCon2 A to the pedal; JVSControlsWidget.cpp labels it Foot Pedal. Bind coin JVS/Coin1, pedal USB1/guncon2_A, trigger USB1/guncon2_Trigger and pointer USB1/guncon2_Pointer. Actual control behavior still needs live validation across held inputs and packet cycles. Generic JVS button 1 is not the pedal mapping.

## Release gates

Replay verified EX slot9/11 controls from CTA-Link-Checkpoints-v002.zip (and v003 delta if available), then reproduce JP linked attract, native two-player selection, tutorial, Story 1 combat and independent scoring/remote controls. Verify actual peer hit propagation and transitions. Only then investigate continuous timing preserving the original receipt contract. Original CHD, JP/EX dongles and SRAM hashes rechecked unchanged; all test VMs stopped. No automatic writable JP registration or merge. Main advanced separately; local full suite is not a merged-main qualification.
