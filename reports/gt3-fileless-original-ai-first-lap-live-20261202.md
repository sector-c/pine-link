# GT3 USA v1.10: original player-car AI takes over in a fileless linked race (2026-12-02)

**LIVE MILESTONE PASSED: first complete, game-recorded 1:19.026 lap on Super Speedway driven entirely by original GT3 AI, plus sustained original two-console PFIS.** No external steering/throttle after AI handoff. Stock PCSX2 2.9.129, original untouched GT3 ISO, **zero user .pnach**, no emulator pause, native 32 KiB allocations and both guest-installed 13-site PiNE.LINK adapters.

**NOT YET PASSED IN THIS RUN:** full 2-lap finish or GT3 results transition, two separately confirmed player HUDs, normal graceful exit, production-safe dynamic driver toggle. First run ended due to its preconfigured elapsed-time limit while the HUD showed Lap 2/2, not because a race result was observed.

## Source and exact original-game ownership

Original GT3's dynamic driver source byte `DynCarState+0x3E9` is **not** the pit/finish `ctrlMode+0x534`. The original `RaceCarState` is conductor `+0xC8`; dynamic state is car `+0xF84`. Source `0` means pad; **source `1` means GT3's own AI drives the player car with pad decoding**. The original decoded USA v1.10 CORE has a byte load at `0x001E3C08=0x820203E9` and matches the decomp class layouts.

The active i.LINK race's original objects reside **above the GT3 global heap's 0x01F00000 limit but below 0x02000000 EE RAM limit**. A first overly narrow research guard correctly refused any write while the host checked the wrong heap boundary. The corrected guard walks original reciprocal object pointers without guessing an allocated-car address:

- Render thread static active and requested object `0x00350B10/14` both equal `0x01FCAC30` (original active RaceBase, vptr checks).
- RaceBase `+4/+8` gives RaceOrganization / DynamicsConductor, with organization `+0x3C` referring back to RaceBase.
- Conductor `0x01FD74F0`; original local player `car[0]=0x01FD75B8`, whose organization/conductor backpointers agree.
- Conductor `+0xBBB4` matches original static CarBoxList `0x00352178`; conductor `+0xB7A8` matches original course `0x0035217C`.
- Original player-car control-source address **`0x01FD8925`** in each independent guest virtual address space. The original guest values were `driver=0`, `ctrlMode=0`, `noController=0`, car index 0.

[Guarded research helper](../research/gt3/native_race_ai_takeover.py) first verifies the active original race in **both** owned guests, original game revision, complete native adapter installation status `2/2` and two ready workers. It runs under the **existing relay's PINE serialization lock**, not a new simultaneous PINE connection or guest pause. Each guest is modified with only **one PINE Write8 opcode 4** to set its local original player-car driver source from `0` to `1`; the adjacent 3 bytes are read back unchanged. No rewrites of physics, car position, speed, code, ROM, ISO or card data.

## First live fully autonomous race outcome

- At **t=333.764 s**, both live local player records were checked and switched; trace `ai_enabled` reports two peers, control addresses `0x01FD8925/0x01FD8925`, source 1. No operator-controlled steering or accelerator input followed.
- Immediately before, lead GT3 HUD was motionless at 0 mph. Under original guest AI, it accelerated to **30 mph**, then **89 mph** in third, then **114 mph** in fifth. Screenshots prove turning around the banking and returning to normal pavement from a brief off-line excursion, not just open-loop acceleration.
- GUI screenshot `live-043-1.png` verifies actual in-game HUD transition to **Lap 2/2**, displays **first-lap time 1:19.026**, and speedometer **114 mph**. Later images continue showing Lap 2/2 as the AI progresses.
- Both original guests remained installer status `2` with both workers ready; no native host fault reported. At explicit bounded run end (t=618.558s) **15,904 of 15,905 original RPC requests were complete** (one in flight), and original PFIS completion counts were **6,370/6,371** and **6,369/6,369**. **Zero PFIS failed, future or cancelled replies**. Do not treat the one in-flight completion as a proven error.
- The GUI on peer 0 remained a track broadcast/presentation camera; independent controller HUD/finish for that guest was not established. **Do not assert both cars individually completed a lap** solely because both original AI flags were set.
- Test runner owned both PCSX2 processes and reaped them; exit codes `[-9,-9]` required force termination. This is not a graceful shutdown or safe hot-detach qualification.

## Reproducible source and evidence

The exact research helper and regression tests on PR #81:

- `research/gt3/native_race_ai_takeover.py`: git blob **`070d73f4cc0ade367a356a20fcd92a141ff91659`**.
- `tests/test_gt3_native_race_ai_takeover.py`: git blob **`56e9786cb5971717929af19669ccd1320013ecb7`**. **10/10 focused tests** passed using the original decoded CORE, including correct upper EE range, partial-pointer mismatch, non-player, idempotence and adjacent-byte preservation.
- Original linked-race owner runner recorded in `gt3-fileless-original-ai-one-lap-20261202.zip` (SHA-256 **`49d438f8e8745c26b4a15d50a2b4b7eddf97bb9031f451af8ac5489ba4587732`**); includes unabridged trace, source snapshots, before/after 30/89/114-mph and Lap 2/2 screenshots, emulator logs and per-file SHA manifest. No original game executable, BIOS, ISO, emulator binary or save.
- Exact trace SHA-256 `6911d6cda348c45bad05195475b50df981d2efc1c90206e5856a8239d9e0b1ce`; original runner SHA-256 `084137c80bb93fc37bc3db4ce7c00ec5e2d7c6fc903e09754fb0ce6421ee1712`.

## Next qualification

An **extended second owned original two-console race** has been started with the same source and a longer bounded observation window, to observe both laps and the actual GT3 results screen. It must be reported independently, with explicit screenshots, controller-input trace, original PFIS counts and truthful teardown notes. Even if results are verified, retain the research-only gate, per-race AI switch and owner-managed opt-in until original CORE padding/recompiler safety, reset/re-attach and lifecycle handling are qualified. **Main unchanged and PR #81 remains draft.**
