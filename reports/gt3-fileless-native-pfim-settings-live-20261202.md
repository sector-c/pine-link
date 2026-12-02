# GT3 fileless allocator route: sustained PFIM + original i.LINK Settings on both consoles (2026-12-02)

**PASSED in an independent live stock-PCXS2 pair:** Two original GT3 USA v1.10 images, untouched user ISO, stock PCSX2 2.9.129, private owned/disposable instances with `EnablePatches=false`, no external `.pnach`, no emulator pause. Both guests acquired allocator-owned 32 KiB blocks, installed all 13 dynamically relocated EE hooks from guest code, started both native EE workers, then performed original two-console i.LINK discovery. The original graphical i.LINK Battle Settings screen showed complementary **Console ID 2** on guest 0 and **Console ID 1** on guest 1, each with Compete and Broadcast visible.

**Not yet passed with fileless route:** Compete entry, original PFIS race traffic, two controllable race HUDs, race finish/results, reset/save-state safety, graceful shutdown, portable default-enabled launcher.

## Reproducible live sequence

- Two freshly launched, independently owned PCSX2 guests; no game ISO duplicate or modify, no boot patch. Original global allocator `0x004B2C10`, original original driver idle, original game identity and owned PINE sockets checked before any guest writes.
- The **four-span original-CORE ABI-restoring** fileless gate was delivered over PINE to strictly checked original padding (not an owned executable allocation), never via PCSX2's patch discovery. The borrowed CORE span ownership / live host-hotpatch JIT safety remain research risks.
- Two live original-game i.LINK selections, each visually attested at the highlighted last Arcade menu row, led to **two genuine GT3 `memalign(64,32768)` allocations at `0x01D205C0`** (same address but separate EE VM). Both received identical 2,468-byte dynamically linked resident guest package, SHA-256 `66838b5a0686d70bb29f9f27e0e7e44dfed0d5d87cc425f4aa0007287551dc53`.
- Host attached with two peers, zero preinstalled, before enabling either ready pointer. Each guest installed the 13 relocated native hooks itself at the second I.LINK entry, reporting status `[2,2]`. Host checked code and inventory and both workers became ready.
- A **third visually confirmed I.LINK selection** on both consoles began sustained original PFIM discovery. At t=105s host had 76/76 requests; t=110s 338/338; t=125s 1150/1150; t=134s 1666/1666.
- At t=134.667s the actual guest screenshots were captured: guest 0 **Console ID 2**, guest 1 **Console ID 1**, both **i.LINK Battle Settings / Compete / Broadcast**. This confirms the link-menu transition, not merely a synthetic PFIM counter.
- Final t=144.668s: both guest statuses `[2,2]`, workers `[true,true]`, topology generation **2**, original native RPC requests/completions **2226/2226**, callbacks published **2232**, PFIM per guest **1155/1071**, PFIS per guest **0/0**, no reported host fault. Both owned emulator processes were later terminated; exitcodes **-9/-9** after bounded graceful timeout, so shutdown was **not graceful**.

## Important runner fix

One preceding retry failed because the script navigated console 0's Arcade menu before starting console 1. While console 1 sat idle it entered GT3 attract-mode race footage. The screenshot classifier correctly refused input, and the original boot/allocator logic was not implicated. The successful runner (`run_fileless_dual_live_v3_parallel.py`) navigated **both consoles concurrently** and confirmed their individually highlighted I.LINK rows before each Cross. No blind menu-key bursts or assumptions of identical menu initial selection.

The real-socket PINE serialization lock and fail-closed per-guest integrity checks previously added to PR #81 remained enabled; no original game file writes or user-profile modifications were performed.

## Evidence / tests / source

- `gt3-pr81-fileless-native-pfim-settings-verified-20261202.zip` SHA-256 `79fc69be75da7cab0b1b360b944ef33a20600d997384ad1460a6a36f9b4e7202`, 2,630,564 bytes, provided as a conversation artifact. Includes the complete actual event trace (SHA-256 `604a1eb47787dfe2e785c8796a9d0ae9c55e88211fb8af6ee14f1e682463380f`), original emulator logs, both original i.LINK Settings screenshots, latest module code, parallel menu runner (SHA-256 `a243471c8c727f2464665c3e2dc57155a04c6124cc7ef2822f1195cc74b6c938`), corrected tests, focused regression logs, per-file SHA manifest. No original ISO, BIOS, emulator binary, private settings or save state.
- Tests `GT3_ORIGINAL_CORE_DECODED=/path/to/private/core.decoded python -m unittest tests.test_gt3_fileless_dynamic_guest tests.test_gt3_fileless_dynamic_cohort tests.test_gt3_fileless_late_gate_v2 tests.test_gt3_fileless_late_gate_v3 tests.test_gt3_pine_serialization tests.test_gt3_arcade_ilink_visual_guard tests.test_gt3_arcade_menu_observer tests.test_gt3_late_allocator_relocation tests.test_gt3_automatic_transaction_candidate -v`: **57 passed, zero skips** using original CORE SHA-256 `e7a00af1e924711e2441c9c0c00ad3a1f4b3f8b251cafac644a94d059abf3645`.
- New [`test_gt3_fileless_late_gate_v3.py`](../tests/test_gt3_fileless_late_gate_v3.py) corrects stale test imports to actual live-used gate v3 and asserts all original MIPS argument restorations, exact four spans and SHA-256.
- Earlier staged-only and first initial-PFIM live reports remain valid **distinct** checkpoints; do not sum counters across runs.

## Next qualification

Use this exactly proven fileless dynamic guest path to select **Compete on both original Settings screens**, follow the actual original track/class/car selections, demand original PFIS frames from both guests and a verified lap HUD. A clean subsequent same-cohort race entry, post-race/results, save-state/reset, temporary CORE scratch ABI safety, PCSX2 JIT consistency, portable launcher, and robust dispose are separate requirements. Keep research PR #81 draft and the existing main pause-gated route unchanged until those are demonstrated.
