# GT3 USA v1.10: stock-PCSX2 global heap allocation-chain runtime audit

Date: 2026-12-01

## Test setup
- Original complete GT3 USA v1.10 ISO: 3,878,649,856 bytes; boot ELF `PBPX_955.03`, known CRC `8AA991B0`.
- Original stock PCSX2 AppImage 2.9.129, isolated XDG profile, Xvfb, PINE enabled at slot 28011 through Unix socket.
- No EE writes, no pauses, no modified CORE or bootloader; reads only.
- New local script `/mnt/data/gt3-analysis/probe_heap_chain_lifetime.py` used to launch PCSX2 and poll; reusable CLI-only probe `research/gt3/global_heap_chain_probe.py` is committed with this report.

## What was inspected

The in-game global `pdistd::Allocator` at `0x004A9EC0`, including the six control words, and the full *address-ordered* allocation-header linked chain beginning at `0x004B2C10`. Each 16-byte block header contains `prev, next, prevFree, nextFree`. The fields `prevFree=nextFree=0xFFFFFFFF` mean allocated; both other values mean free. For every sampled chain, the observer checked pointer alignment, strictly increasing next addresses, previous links, marker consistency, and eventual termination at `0x01F00000`. Control words were reread after the survey to catch some mid-scan mutations.

### Actual read-only runtime results

| Elapsed from emulator launch | Blocks | Allocated | Free | Chain errors |
|---|---:|---:|---:|---|
| 2.10 s | Not initialized | - | - | - |
| 5.11 s | Not initialized | - | - | - |
| 8.11 s | 4 | 3 | 1 | None |
| 11.12 s | 18 | 10 | 8 | None |
| 14.13 s | 42 | 26 | 16 | None |
| 17.14 s | 59 | 37 | 22 | None |
| 20.15 s | 59 | 37 | 22 | None |
| 23.17 s | 59 | 37 | 22 | None |
| 26.18 s | 59 | 37 | 22 | None |
| 29.18 s | 59 | 37 | 22 | None |

Samples ran with original complete media over a 30-second cold boot. At 8.11s the global allocator's first three blocks were allocated with payloads `0x004B2C20` (32 bytes), `0x004B2C50` (32 bytes) and `0x004B2C80` (108,544 bytes). These are **game allocations**, not safe storage for a PiNE.LINK adapter. The chain grows during ordinary boot and then remains structurally unchanged in the final five samples.

## Results and restrictions
- **Verified:** The decomp-derived header layout and block-marking semantics match a full, live, stock emulator allocation-chain traversal. The allocator is actively used by the game during boot and its list stays valid after the observed allocation burst.
- **Not verified:** any new allocation owned by PiNE.LINK; executable permissions or CPU JIT coherence; menu backtracking; i.LINK session handling; race completion.
- PINE sampling is not synchronized to guest execution and the two-pass global-object check is **not an atomic snapshot**; a concurrently modified chain could produce transient errors or pass coincidentally.
- Allocation count stability is not equivalent to permanence through state transitions. It merely records an idle period in this one run.

## Design guidance
The next experiment should use a minimally invasive method for a **distinct allocation from GT3's global heap**, retain its pointer and detect whether GT3's own `free` or arena reset ever claims it. Separately track and never confuse the Arcade menu's transient 3.5-MiB backing allocation, which is freed on exit. Preserve the already functioning relay until an owned allocation survives enter/exit transitions and CPU execution semantics are validated.

No PR production code or stock game RAM was modified in this test.
