# GT3 USA v1.10: original PFIS race on completely fileless dynamic allocator installer (2026-12-02)

**PASSED LIVE:** Two owned, separate, original GT3 USA v1.10 sessions on stock PCSX2 2.9.129 ran the **fileless GT3-native-malloc 32 KiB** bootstrap, dynamically relocated full 2,468-byte EE adapter, guest-installed all thirteen original native networking hooks, completed i.LINK Compete negotiation, and reached the **Super Speedway lap 1/2 race scene**. Original PFIS frames were sent and completed on both consoles, with no PFIS error/future/cancelled replies.

**Original game ISO remained untouched, stock PCSX2 executable unchanged, zero external .pnach files, no emulator pause, no game ISO copy.** Private, disposable PCSX2 **config profiles, logs and screenshots were generated** for the controlled experiment; this is not literally zero filesystem writes. No game files, BIOS, user saves or emulator executable are distributed.

## Full live test result

| Native observation | Guest 0 | Guest 1 | Total |
|---|---:|---:|---:|
| Guest 13-hook installer status | 2 | 2 | 2 of 2 installed |
| Original PFIM requests / completions | 1007 / 1007 | 1520 / 1520 | 2527 / 2527 |
| Original PFIS requests / completed frames | **1595 / 1595** | **1595 / 1595** | **3190 / 3190** |
| PFIS failure/future/cancelled replies | 0 / 0 / 0 | 0 / 0 / 0 | **zero** |
| Host callback acknowledgements | 1521 | 1008 | 2529 |

Final bounded test stop t=301.800s: **5717/5717 total native RPC requests/completions**, 2529 published callbacks, original topology generation 2, two workers ready, guest installer statuses `[2,2]`, no reported host fault in live trace. The host was purposefully stopped after sustained frame exchange; **neither car finished a lap, the 2-lap results transition was not observed, and two independently controllable racing HUDs were not demonstrated**. Guest 1 displayed a real race HUD and lap 1/2. Guest 0 displayed the track in a camera/presentation mode. No independent second-car control was established.

At t=311.965s the exact owned emulator processes were reaped; exit codes **[-9,-9]** indicate forced SIGKILL after the bounded graceful termination window, not graceful emulator exit.

## Verified original game path

1. Two fresh, separately owned disposable PCSX2 processes; private PINE sockets checked against `SO_PEERCRED`, original GT3 identity and the initialized original driver/allocator.
2. **Four-span ABI-restoring PINE-only CORE gate v3** installed in verified original CORE padding. No PCSX2 external patch, no first-boot pre-heap reservation. This after-return padding is research-qualified, not formally allocated.
3. Both actual Arcade i.LINK rows visually verified before guest inputs, using the source's conservative screenshot admission guard. First i.LINK call allocated a real GT3-owned native 32 KiB block on each independent EE at `0x01D205C0`. Each guest received a freshly linked **2468-byte adapter + native guest transaction** at that returned pointer; payload SHA-256 `66838b5a0686d70bb29f9f27e0e7e44dfed0d5d87cc425f4aa0007287551dc53`.
4. Host attached to the two freshly staged guests with **zero preinstalled**, then armed both ready pointers; the next two visually verified i.LINK selections caused guest installation of exactly 13 original instruction sites and subsequently original PFIM discovery. No host wrote the 13 original game hook sites.
5. Both original Settings screens showed complementary Console ID 2 and Console ID 1. Both accepted **Compete**, with guest 0 visibly showing Waiting and guest 1 visibly showing the synchronized countdown.
6. Lead console 1 advanced through **Super Speedway**, Class C / Altezza RS200, and Racing setup, while the other console waited. The original game then entered track/race presentation and showed a **lap 1/2 HUD** on guest 1. Both peers exchanged original PFIS frames until the explicit bounded test stop.

The trace covers 8,916 host polling passes and proves the concrete PFIS counters independently of the GUIs. No claims are made about remote car position correctness from transport counters alone.

## Preservation and reproducibility

- Complete 55-file source/evidence ZIP supplied to the conversation: `gt3-pr81-fileless-native-pfis-race-verified-20261202.zip`, SHA-256 `1c6f193a7a626f586be105cd01dde191d1f77843d265a034b84915fa2f27c8a7`, 7,903,237 bytes. Includes the exact independent research runner, all importable source modules and MIPS assembly, original live events, both original emulator logs, actual arcade settings/Compete/track/race screenshots, corrected regression tests, test run output and a per-file SHA manifest. Excludes original game media, BIOS, emulator binaries and private game saves.
- Live trace SHA-256: `29e97f4eff5cbc4dd288ca03157ffd4549190e885d057b87054b4786752d0a76`.
- Exact experimental runner `run_fileless_dual_live_v3_race.py` SHA-256: `903b32337f25d721bebbaa182768e537a716a0b829fa61f2d46e848c65fcedf9`. It has hardcoded private /tmp emulator/Xvfb paths and a test-only `command.json` manual game input contract. **It is not a portable or production launcher.**
- The existing GitHub branch contains `fileless_dynamic_guest.py`, `fileless_dynamic_cohort.py`, `fileless_late_gate_v3.py`, original MIPS sources and the relocated adapter/host bridge, plus tests.
- The original private decoded CORE SHA-256 `e7a00af1e924711e2441c9c0c00ad3a1f4b3f8b251cafac644a94d059abf3645` passed original image admission. The broad 9-module relevant reconstruction suite passed **57/57** with this original CORE available.

## Remaining gates before integrating PR #81 into normal PiNE.LINK

- Prove true multiplayer gameplay control on both originals, completed laps, the actual results transition, abort/restart in the **same hooked guest cohort**, and stable repeat race / link teardown.
- Replace after-return CORE padding (currently statically scanned, but **not formally owned**), or bound and validate it across more PCSX2/JIT/settings versions. Prove fail-closed reset/savestate behavior and reliable guest instruction-cache coherency.
- Package in an **explicitly opt-in, owner-managed launcher** with no modified/duplicated game media, cross-platform process and PINE ownership, no file-based boot patch, safe input timing and process fault handling, without silently altering the existing pause-gated default.
- Fix graceful emulator teardown. Never free dynamically installed EE code or close live hooked guests before those exact disposable processes have exited.

**Main remains unchanged. PR #81 remains research draft until these safety/normal-launch integration gates are complete.** The user goal of fileless, no-pause native multiplayer now has real two-console Super Speedway PFIS evidence, not just an allocation proof.
