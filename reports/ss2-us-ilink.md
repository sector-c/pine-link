# Silent Scope 2 USA i.LINK research and first linked gameplay — 2026-11-27

Original user-provided SilentScope2.7z: extracted USA BIN/CUE, ELF SLUS_202.43, SYSTEM.CNF and original IOP modules. ELF SHA-256 43aa127051bbb0b88210dac0f0ad6df4af5c256ac0843e13543afad818abefed, size 1337520, word-XOR CRC 6689682D. Live PINE reported SLUS-20243 / 6689682d / 1.00 / running on two independent stock PCSX2 v2.9.129 Linux instances. Audio initialization fell back to null; independent data profiles, Xvfb displays and Unix sockets. No emulator/ISO modifications. No original game assets committed.

## Static contract

Calls at 0x191404 and 0x190FA0 supply 0xBA (186 words = 744 bytes) to the fragment sender 0x197510 and reassembler 0x1973F0. The sender materializes two 492-byte records at 0x003AF770; header u32 counter, fragment index (0/1), wrapping sum of meaningful payload words; first payload marker 0x2CC. Second record checksum covers only 66 words, not trailing padding. Native receiver at 0x1971F0 writes a 16-entry ring 0x003AD8B0, advances next-write index 0x00246988 and count 0x0024698C. Native reassembler scans backward from the producer index; it does not itself check the additive checksum in the traced function. Bridge validates both checksums and uses count-last publication. Native discovery compares EUI-64 and ignores self; both stock instances reported the same local EUI-64 and connected=0. We leave native connection flag (0x00246990), EUI-64, socket handles, code, and IOP unchanged. This is game-layer relay, not a virtual IEEE 1394 socket. Exact original code signatures in the active profile are pinned to this revision.

## Live scratch proof of concept

Ten samples per VM showed changing valid two-record groups. A 10-second direct relay published 284/283 groups A->B/B->A; one rejected snapshot. A 60-second session published 1789/1790; two rejected snapshots; native title changed from SOLO PLAY AVAILABLE to LINKED PLAY AVAILABLE, and selecting Linked Play with duplicate Link IDs triggered the native same-ID error. Player2 was configured through Options > System Settings > Link ID, not memory patching. A subsequent 90-second relay published 2675/2670 groups; three rejected snapshots. Both players entered native linked mode selection with distinct characters, selected Story, reached the same opening cinematic, and entered Tower Bridge gameplay with opposite perspectives and countdowns 40.93/40.68 seconds in contemporaneous captures. No score/damage propagation, completed stage, or frame-accurate sync claimed. Publication counts not proof of every record being consumed.

## Dedicated engine live test

The final dedicated engine and schema-3 profile were loaded in a scratch harness against the same two live VMs. In 15 seconds each direction published 441 groups with zero invalid snapshots. A->B busy=1 duplicate=3412; B->A busy=26 duplicate=3387. Pre-test ring state (14,0,0) and (8,0,0); post-drain (0,0,0) and (10,0,0), in index/count/native-connected order. This confirms bounded relay and natural queue drain, not a full cold-boot run through the packaged supervisor.

## Runtime implementation and remaining qualification

Schema 3 and a dedicated SS2 engine are isolated on research/ss2-us-ilink. Existing Time Crisis schemas remain unchanged. The engine uses a single bounded polling loop, exact identity and ten signatures, two stable snapshots, both checksums, distinct endpoints, queue bounds, native disconnected state, and count-last writes. On shutdown it stops publishing and waits for native drain without clearing guest data. Any uncertain post-publication fault latches supervisor shutdown; restart VMs. No packet data or game images committed. PINE cannot offer atomic compare-and-write or coherent snapshots; a game reset or native receiver race is still possible. This is experimental. Future gates: sustained independent control/damage verification, transitions, repeatable cold boot, clean disconnect, Windows. Scratch relay gameplay and packaged engine qualification are distinct.

## Focused regression tests

Six SS2-specific tests passed locally using the exact committed engine and profile and a scratch subset of the registry and PINE helpers: revision/map rejection, checksum and padding, ring wrap/count-last, busy/invalid/duplicate/native-connected and identity rejection, duplicate endpoints, and uncertain transport failure. Full repository regression suite and packaged CLI cold boot have not been run in this environment.
