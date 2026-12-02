# GT3 fileless late-allocator: both i.LINK settings screens and sustained PFIM (2026-12-02)

**LIVE MILESTONE PASSED:** Two independently owned, stock PCSX2 2.9.129 processes booted original untouched GT3 USA v1.10 in isolated disposable Linux/Xvfb profiles **without any user .pnach, ISO copy or manual emulator pause**. The original game's late allocator supplied native-owned 32 KiB blocks, after which PINE staged the dynamically relocated adapter/installer; the native guest installation and third i.LINK transition succeeded. Both GUI captures show authentic i.LINK Battle Settings with complementary Console ID **2** and Console ID **1**, each offering **Compete** and Broadcast. The native relay exchanged sustained original PFIM requests.

**NOT PASSED:** Compete confirmation in this test, track/race PFIS exchange, second controllable HUD, lap/result transition, same-cohort race reentry, safe public launcher/teardown, or general original-game and EE JIT cache safety. The earlier 5,053-frame PFIS success came from a separate boot-patch route and is NOT evidence for this new fileless route.

## Live original observations

- Exact 1024x768 screenshot observations visually verified I.LINK Battle highlighted before each game selection. The experiment used the ABI-corrected four-span original-CORE guest gate and original `memalign(64,32768)` without a boot .pnach.
- After fileless allocation, both guest 13-site native transactions reported installed `[2,2]`. Both native mailbox workers were ready and remained ready throughout this run; topology generation 2.
- **At t=104.166 s**, the third i.LINK selection was issued in the two guests after their workers were ready.
- At t=134.667 s, actual GT3 GUI captures show i.LINK Battle Settings, Console IDs 2/1, Compete options. The host had processed 1,666 native requests and completions by t=134.668.
- Final t=144.668: **2,226/2,226 original native RPCs**, all PFIM (1,155 from guest 0, 1,071 from guest 1), **2,232 callbacks**, PFIS 0/0, PFIS failures 0, both guest statuses `2`, both workers ready, zero host-reported faults.
- At t=154.84 the exact two research PCSX2 processes were disposed with exit codes `[-9,-9]`, requiring force termination; do **not** present this as graceful emulator shutdown.

## Evidence and attribution

Conversation artifact `gt3-pr81-fileless-two-console-settings-20261202.zip` (SHA-256 `44c8f98fdb3dcf04fa4cb814258d2f5e2dca7ad0a2bf8c146394f42e8b7a0fd7`; 690,527 bytes) contains the complete 9,031-byte chronological JSONL trace (SHA-256 `604a1eb47787dfe2e785c8796a9d0ae9c55e88211fb8af6ee14f1e682463380f`), GUI screenshots for both consoles, exact experimental runner `run_fileless_dual_live_v3_parallel.py` (SHA-256 `a243471c8c727f2464665c3e2dc57155a04c6124cc7ef2822f1195cc74b6c938`), and per-file hash manifest. The archive excludes BIOS, ISO, emulator executable and private profiles.

A separate, less successful retry revealed that navigating one console through the entire Arcade menu before observing the other permits the second to leave Arcade unattended. [`arcade_ilink_paired_nav.py`](../research/gt3/arcade_ilink_paired_nav.py) and [its eight tests](../tests/test_gt3_arcade_ilink_paired_nav.py) now offer round-robin fail-closed navigation. This helper was tested **offline**, but the completed live run above used its own visually verified original i.LINK navigation; do not claim the new helper had been integrated or itself run live. The same original-CORE focused regression suite plus new paired navigation passed **66/66** tests locally.

## Next gates

1. From both verified i.LINK Settings screens, select **Compete** and independently verify original linked track/lobby flow. Continue to authentic dual-console original PFIS completions while preserving strict owner identity, no pause and no pnach.
2. Verify that abandoning a race returns both consoles to another same-cohort setup with no reinstallation, and separately complete a race for actual results-screen lifecycle.
3. Integrate the research-only fileless dynamic route into a portable, explicitly opt-in owner-managed launcher with safe cleanup of every process and no copied user game files. The four CORE after-return padding spans remain original-game padding rather than formally allocated owner-claimed code storage; current successful runs do not eliminate all JIT and concurrency risks.

**Main remains unchanged**, PR #81 stays research-only until this route's own PFIS and lifecycle safety are established.
