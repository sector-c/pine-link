# Dynamic GT3 installation: research checkpoint

Scope: original GT3 USA v1.10 (PBPX-95503, 8AA991B0), local stock PCSX2. This branch is experimental and must not activate GT3 in the production registry.

## Reported live evidence (not independently reproduced here)

- Native page manager transitions from `ar/top` to `ar/connect`; countdown starts at 540 frames and times out normally without nodes.
- Original heap base 0x004B2C10. Native allocation returned 0x01D205C0 (64-byte aligned, 4096 bytes), with allocation marker 0x504C4131.
- A 64-byte routine in that allocation executed with marker 0x504C4132.
- Callback and temporary buffer restored; allocation returned to the native free list; 17/17 original instruction words matched; menu reentry and clean exit reported.
- The initial bootstrap used an inactive race-frame buffer. Empty contents alone are not proof of exclusive ownership. The full adapter was not installed.

## Open gates

1. Retain exact proof script, assembly, identity, callback discovery and repeatable traces; distinguish observed pointers from stable revision anchors.
2. Eliminate dependence on fixed mailbox addresses and module-global layout mutation. Test independently allocated arenas in multiple endpoints.
3. Establish a supported, reversible boundary for native RPC routing. The modified-core proof replaced eleven direct call sites, suppressed physical callbacks, and started a worker at binding. A menu callback alone does not replace these pathways.
4. Qualify worker shutdown, pending replies, menu exit, emulator reset and host disconnect before claiming hot removal.
5. Repeat with stock PCSX2, unmodified media, no PNACH, two consoles, a full race and clean reentry; qualify larger sessions separately.

Do not distribute game binaries or claim stock-image gameplay from the allocation marker alone.
