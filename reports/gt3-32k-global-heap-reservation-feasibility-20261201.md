# GT3 global heap: 32 KiB ownership feasibility replay (2026-12-01)

This was a **read-only, offline replay** of three full global-heap snapshots captured from unmodified GT3 USA v1.10 in stock PCSX2. It is NOT a successful live malloc or persistent adapter installation.

Stages:
- Title after Arcade exit: 71 blocks, 44 allocated, 27 free; full-chain SHA-256 `d0859a6fc9680912a71fac59c4df4b0dbd349825fca403fdc24230d7e56f7c1c`.
- Arcade: 70 blocks, 43 allocated, 27 free; SHA-256 `1e4bf057df5d0a03b426c13df9ff6038848364059731ef6806e45c0d11bf54d1`.
- Arcade reentry: 70 blocks, 43 allocated, 27 free; same Arcade SHA-256.

For a 32,768-byte block aligned to 64 bytes, the first fitting *unreserved* title-screen free placement `[0x014AD540,0x014B5540)` overlaps an **allocated** block in each Arcade snapshot. This directly illustrates why PINE must not assume that an unused RAM address remains unused across state transitions.

A common free interval `[0x01D205C0,0x01F00000)` was present in all three captures, with 1,964,608 bytes of aligned capacity. This only shows a possible capacity/placement envelope; it **does not give PiNE.LINK ownership of that interval** or promise future menu/race allocation won't consume it. All five local offline feasibility regression tests passed.

**Blocking next experiment:** invoke the game's own initialized global `malloc` or `memalign` and retain a distinct returned pointer, then confirm its allocated `pdistd::Allocator::Rep` header after Arcade enter/exit/reentry. The experiment did **not** invoke guest malloc, write guest RAM, prove JIT coherency, or run a race. Keep original game allocations, relay and main untouched.

The source code and JSON result of this local replay are included in the accompanying downloadable evidence zip in the conversation.