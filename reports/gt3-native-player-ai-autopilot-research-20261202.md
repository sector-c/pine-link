# GT3 original AI takeover for fileless i.LINK two-console finish test (2026-12-02)

## Research result

The **original GT3 USA 1.10** already has per-car AI; do **not** transplant or inject a replacement steering algorithm. There is a distinct original control-source byte at `DynCarState+0x3E9`: `0` player pad, `1` CPU drives the player's car with pad decoding, `2` independent CPU car. These are **not** `DynCarState.ctrlMode+0x534`, which controls pit/finish and other states. The car also already contains its AIDriver at `RaceCarState+0xEC8`. The original car state begins at `RaceCarState+0xF84`.

Decompiled-original source:
- https://github.com/Silentwarior112/gt3-decomp/blob/main/core/include/game/sound/T288_car_sound.h
- https://github.com/Silentwarior112/gt3-decomp/blob/main/core/include/game/race/dynamics/T305_dynamics_conductor.h
- https://github.com/Silentwarior112/gt3-decomp/blob/main/core/include/game/car/physics/T167_rigid_body.h
- https://github.com/Silentwarior112/gt3-decomp/blob/main/core/include/game/race/core/T125_race_organization.h
- https://github.com/Silentwarior112/gt3-decomp/blob/main/core/include/game/race/core/T129_race_base.h

Cross-check against private decoded original CORE (SHA-256 `e7a00af1e924711e2441c9c0c00ad3a1f4b3f8b251cafac644a94d059abf3645`):
- `0x001E3C08 = 0x820203E9` reads the control source as a signed byte from dynamic state at offset `0x3E9`.
- `0x001F2B68 = 0x240316DC` confirms original car-record stride `0x16DC`.
- `0x001F2B70 = 0x244200C8` confirms the first car at conductor `+0xC8`.

A **live race pointer-chain lead** is the static original global at `0x00352178`, which stores a CarBoxList pointer whose first word points to the active DynamicsConductor and whose address is conductor `+0xBBB4`. GT3's original `RaceCarState car[0]` is conductor `+0xC8`, with a backpointer to conductor at car `+4`; organization `+0x3C` points to the race, whose `+4/+8` point back to organization/conductor. Static course pointer `0x0035217C` and conductor `+0xB7A8` should agree. **This pointer chain must be independently verified in a live stock i.LINK race before writes**; guest objects are reallocated when races exit.

Proposed local-player control address:
```
car = conductor + 0xC8
dyn = car + 0xF84
control = dyn + 0x3E9 = conductor + 0x1435
```
Control word's low bytes are car index, driver source, no-controller flag, steering-assist. Use a **single PINE Write8** operation (opcode 4, address, value 1), never Write32, preserving adjacent fields. PINE must have strictly matched owned running original GT3 revision, both guest installer statuses 2, both workers ready, real original race scene observed on both guests and intact backpointers. Always reject a changed pointer between reads, wrong driver source, nonzero ctrlMode/no-controller, or any unexpected value. A second live PINE connection cannot be presumed independent: current PCSX2 tests can block its servicing while the relay's original connection is active; serialize the probe with the host's existing PINE reads, **not emulator pause**.

Independent modern reimplementation contextual support (different online protocol, **not** original i.LINK qualification):
- https://github.com/matt-pulsipher/GT3-revisited/blob/main/docs/dev/AI.md
- https://github.com/matt-pulsipher/GT3-revisited/blob/main/docs/behaviour/ai.md
- Its tests include `net_exact_duel_autopilot` and `RaceVehicle::ai_take_over`. This motivates the original-byte approach but cannot establish GT3's original PFIS or finish without a live stock test.

**Qualification update (later December 2): PASSED.** The original AI-control byte was independently switched and read back in both stock original GT3 i.LINK guests, with both 13-hook native workers installed and no pause or .pnach. The first original two-console trial reached Lap 2/2 after a verified 1:19.026 lap. A second complete live run reached original **RACE RESULTS**, first-place Altezza RS200(J), two laps totaling **1:53.278** (1:04.336 + 0:48.942) while both AI flags remained set. The original host completed **20,533/20,533 native RPCs**, including **17,991/17,991 PFIS frames**, with zero reported PFIS errors. See [the full two-lap results report](gt3-fileless-original-ai-two-lap-results-live-20261202.md) and its downloadable evidence ZIP. The second peer's separate controllable HUD/results and production-safe process teardown remain unverified. Keep PR #81 research-only and main unchanged.
