# GT3 USA v1.10: VERIFIED 32 KiB global allocation survives Arcade exit/reentry

Date: **2026-12-02**. Original complete GT3 USA v1.10 ISO, stock PCSX2 2.9.129, original BIOS, PINE Read32. No further game-memory writes or debugger register changes during the menu cycle. The previous debugger-assisted original GT3 `malloc(0x8000)` returned `v0 = 0x009C4100`, verified against header `0x009C40F0` in the same still-running emulator session.

A duplicate emulator instance was stopped, and PINE was reattached to the **original** session preserving that actual allocation. Controller input then navigated to the visible Arcade Mode selection screen, back to the title with Triangle, then returned to the visible Arcade selection screen. Each state was documented with screenshots and an independently captured full global allocator address chain.

| Stage | Allocated blocks / total | Persistent 32 KiB at 0x009C4100 | Arcade menu 3.5 MiB at 0x009CC140 | Address-chain SHA-256 |
|---|---|---|---|---|
| First visible Arcade | 44 / 72 | Allocated | Allocated | `258aa3b4a1d2693d79ea0413835aa6c38029048beb813e6c8984d765f1be4135` |
| Title after exit | 45 / 72 | Allocated | **Absent** | `92e4a1dbd1ecba4239e43e4bb71c655a941395c8f8939a43956ee9505177aed4` |
| Second visible Arcade | 44 / 72 | Allocated | **Allocated again** | `258aa3b4a1d2693d79ea0413835aa6c38029048beb813e6c8984d765f1be4135` |

The persistent block retains `header=0x009C40F0`, `next=0x009CC100`, and `prevFree=nextFree=0xFFFFFFFF` at every stage. The Arcade backing block when present has `header=0x009CC130`, `next=0x00D4C140`, and the same allocated markers. The global allocator spans `[0x004B2C10, 0x01F00000)`. The three-stage verifier passed with zero errors and six synthetic regression tests passed locally.

**Result:** The distinct global-heap allocation from GT3's own `malloc` *survived an actual Arcade exit/reentry cycle*. GT3's own temporary Arcade 3.5 MiB allocation was freed and recreated. This resolves **the Arcade menu lifetime blocker**.

PCSX2 successfully saved a slot-1 savestate after the second menu visit (`PBPX-95503 (8AA991B0).01.p2s`, 19,457,320 bytes), but it has not been independently reload-tested and PCSX2 warned about MTVU savestate stability. The full live snapshots, GUI screenshots, tests, audit result and optional savestate are bundled with the conversation's downloadable evidence archive, not committed to GitHub because it contains original game-state memory.

**Not verified:** Guest-owned automatic allocation without debugger intervention; installing/executing adapter instructions or EE JIT/cache consistency; whether the allocation survives race transition and race completion; successful two-PC multiplayer in this run. Snapshot allocated markers prove allocator ownership at sampling points, not every possible future game state. Original relay and main are unchanged.

## Slot-1 savestate reload verified

After the successful enter/exit/reenter capture, PCSX2 saved `PBPX-95503 (8AA991B0).01.p2s` (19,457,320 bytes). The original emulator subsequently loaded this exact slot with F3. Its log reported `Loaded state from slot 1` and `EE/iR5900 Recompiler Reset`. After loading, the actual Arcade selection screen was visible, and a fresh read-only PINE snapshot again reported 72 blocks / 44 allocated, including the original 32 KiB payload `0x009C4100` marked allocated. This establishes a successful **same-emulator savestate round trip** and a reusable local start point. It does not independently verify savestate portability across machines or execution of newly installed guest code. PCSX2 warned that MTVU may affect savestate reliability.
