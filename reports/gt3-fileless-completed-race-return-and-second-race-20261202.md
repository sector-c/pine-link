# GT3 fileless i.LINK: first completed race -> natural return to setup -> second race (2026-12-02)

**LIVE MILESTONE PASSED.** Two fresh, separately owned stock PCSX2 2.9.129 processes booted the original unchanged GT3 USA v1.10 ISO with patches/cheats disabled, no external `.pnach`, no game-file copies, and **no manual emulator pause**. The original GT3 `memalign(64, 32768)` late-bootstrap and the guest-owned 13-hook native adapters were installed **exactly once per guest**. The original game then:

1. Entered genuine two-console **Super Speedway / Class C / Altezza RS200(J) / Automatic / Racing**.
2. Executed its own AI takeover of the local player-car record on **both consoles** with one PINE Write8 each (`DynCarState+0x3E9: 0 -> 1`), without subsequent steering/throttle commands.
3. **Completed both laps**, showed a genuine first-place RACE RESULTS overlay with lap 1 **1:07.086**, lap 2 **0:48.942**, total **1:56.028** on Console ID 1.
4. **Exited the completed linked race naturally**, with no controller press after the finish: Console ID 1 returned to **Super Speedway track-selection/setup**, and Console ID 2 showed the original linked **Waiting...** screen. Both stock PCSX2 guests remained the original PIDs, both guest installer statuses stayed `2`, both native workers stayed ready, and **the host/adapter was not reattached, restaged, or reinstalled**.
5. Selected Super Speedway, Class C, Altezza RS200, Automatic and Racing **again** on Console ID 1 without restarting either VM. Both guests displayed the fresh race scene; Console ID 1 showed a new **Lap 1/2** HUD. A fresh read-only audit confirmed both new car records had `driver=0`, so the original one-byte AI takeover was applied **again**, read back as `1` on each console, and the second race's lead car moved to **45 mph** without player controls.
6. Explicitly ended the owned second-race research observation after confirming the renewed original PFIS/relay traffic. **Second-race finish/results were not tested.** Both emulator processes were reaped, but SIGKILL was required after the graceful shutdown window; **graceful application shutdown remains unqualified**.

## Why the original prior attempt appeared stuck on results

The original link-mode result code differs from regular Arcade mode: `ResultLinkBattle::waitEnd` **ignores the controller confirm/skip argument**. Once the first car finishes, a **20-second in-game wait for the remaining cars** starts; a separate **20-second result timer** then ends the race, with an earlier result timer possible once all cars are done. See original decompiled `core/src/game/menu/records/T191_result_link_battle.cpp` in [gt3-decomp](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/game/menu/records/T191_result_link_battle.cpp). The earlier research run stopped while the result overlay was still visible, before allowing this natural transition to finish. This run deliberately issued **zero post-finish inputs** until both GUIs reached the original linked setup.

## Observable chronology in the single unabridged trace

| Event | Approx. t from launch | Evidence |
|---|---:|---|
| Both original processes launched (no external patches) | 1s / 5s | owned PIDs `63311`, `63341`, original ISO path reused |
| One fileless gate/payload/host setup | 18–80s | gate installed, native allocation, upload, host attach/arm, status `2/2` |
| First i.LINK Settings / Compete / race start | 101–306s | complementary IDs 2/1, actual GUI frames |
| First AI takeover | 345.460s | one byte per local car, both PINE readbacks |
| First lap 2 HUD | ~557s | `live-042-1.png`, first lap `1:07.086` |
| First completed RACE RESULTS | ~709s | `live-056-1.png`, total `1:56.028` |
| Native result overlay still held | ~754s | `live-060-1.png`; no postfinish keys |
| Natural result exit (fade) | ~785s | `live-063-1.png`; requests level off |
| **Returned linked setup** | ~807s | `live-065-1.png` track selection + `live-065-0.png` Waiting |
| Second setup advanced | 839–936s | input commands on the same lead console, no bootstrap |
| **Second race entered** | ~991s | `live-082-1.png` fresh Lap 1/2 and `live-082-0.png` same course |
| Second car-record audit | 1018.618s | two original `driver=0` new-race records, same valid reciprocal pointers |
| Second AI takeover | 1031.400s | both readback `driver=1` |
| Second-race autonomous motion | ~1045s | `live-087-1.png`, 45 mph |
| Second AI state reverified | 1069.719s | both `driver=1`, `ctrlMode=0`, valid race objects |
| Explicit second-race stop and final snapshot | 1086.134s | `29,702/29,702` native RPCs, zero host faults |
| Owned emulator teardown | 1096.307s | exact exit codes `[-9,-9]`; **not graceful** |

The original native transport continued in the same `topology_generation=2` throughout. The final **single-session** counters were:

| Original RPC | Guest 0 | Guest 1 | Combined |
|---|---:|---:|---:|
| PFIM request/completion | 1,803 / 1,803 | 2,282 / 2,282 | **4,085 / 4,085** |
| PFIS request/completion | 12,809 / 12,809 | 12,808 / 12,808 | **25,617 / 25,617** |
| PFIS failure/future/cancelled replies | 0/0/0 | 0/0/0 | **0** |
| Total original requests/completions | | | **29,702 / 29,702** |

At the first completed-race return-to-setup, the trace had reached **21,826/21,826** original RPCs. The second race then added further thousands and the final cumulative PFIS counts exceeded the total traffic before the second race by at least **3,791** frames, proving new PFIS completions in the second race even under a deliberately conservative attribution. Do not present the cumulative PFIS counters as belonging to either race alone.

## Reproducible evidence and limits

Conversation evidence archive `gt3-pr81-fileless-completed-race-return-second-race-20261202.zip`: **6,109,482 bytes**, SHA-256 **`5954f694f140b10e5ef0a64b288df3cd5d4e499c007da6cac291606ffbf50c7a`**. Contains the complete unabridged trace (SHA-256 `b3c5d2478ceffb74b99948223f1d373238580738cd8e4e673e18da956a3b2461`), exact disposable runner source (SHA-256 `056bd5def0d02267e63c9cac3fd6acaedb23dc362fe4e92c2cc612e215eb7f85`), native research module snapshots, 14 actual GUI screenshots spanning first result, the natural exit and second on-track AI movement, both emulator logs, final machine-readable evidence and a verified SHA-256 per-file manifest. **No ISO, BIOS, emulator executable, user saves or ISO copy included.** The complete archive is a conversation artifact, not committed copyrighted media.

Tests and caveats: live proof is limited to GT3 USA v1.10 with these original CORE/PCXS2 settings and controlled owner harness. The four transient CORE padding regions are still research hooks without general ownership/JIT/concurrency qualification; no protected hot-uninstall or savestate/reset safety; no production auto-launcher, safe real-user teardown or smooth process close. A full second race to results is not asserted. Do not merge this experimental path into normal PiNE.LINK on the basis of this session alone. **PR #81 remains draft and main remains unchanged.**
