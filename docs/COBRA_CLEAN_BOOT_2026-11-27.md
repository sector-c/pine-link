# Cobra cabinet preparation and clean-boot findings (2026-11-27 MST)

Status: research foundation, NOT playable automatic Cobra support.

## Source verification

Original archive was extracted into an isolated workspace. Stock CBRLOADs recovered from the supplied dongles match all eight built-in instruction anchors per revision.

- EX ELF SHA-256: 61876aaebfd02ad8793ac9b887ee01432d91e8f47c896d5e50e8678fa8f34e89
- JP ELF SHA-256: 1ff83980f604e51e3ededc036f7006bc17c60a3a6c2da18b5cc438e75af04e39
- Source SRAM SHA-256: 4ed6aeefeaa7ca0afb40b62ce91a53ed8d0660c81d8726f4fe441f90dcc7412f
- Original CHD SHA-256: 2f3557d7014b353239aeffb04f0e2eb4e66afacc63a4a5a143e721ff84e784bc
- Original JP dongle SHA-256: 5c957b24ee2571c324357121baf0f5be9df64948af5d335b24a749f55fbb7397
- Original EX dongle SHA-256: aaaca41a454d0c4bab862c57feae19e41bb72db5df8ec02554ddfc24a3f5fd8f

All four original SRAM/CHD/dongle hashes rechecked unchanged after testing. No proprietary files or payloads included.

## Persistent configuration

32 KiB SRAM. Records at 0 and 0x1360, marker 0xaa55aa55 at +0x1354, little-endian checksum at +0x1358. Native checksum table shared across revisions, extracted from verified local ELF (EX file offset 0x48cc90, JP 0x48ce90), not redistributed. Table SHA-256 2c055c798d9cfe7ad23c03b6fca0ae338c623f0708325a79052ce8cf94eb1abc. Accumulator starts at zero and processes each byte through the native 256-entry 16-bit table over the first 0x1358 bytes of each record.

Correct role is a little-endian u32 at +0x1bc, 0 for PCB1, 1 for PCB2. The EX load at 0x2fa030 copies 0x1358 bytes from 0xcf3900 to 0xcf4c60; selector is 0xcf4e1c (difference 0x1bc). JP selector 0xcf501c. Service-menu role stores are EX 0x303410, JP 0x303590. First attempted offset +0x12/bit 0x40 was WRONG: both JP cabinets booted PCB1. Corrected implementation and tests supersede those commits. Original checksum bd58 on both records; corrected PCB1->2->1 offline round-trip is byte-exact with six changed bytes on conversion: 0x1bc, 0x1358, 0x1359, 0x151c, 0x26b8, 0x26b9.

## Linux live qualification

Stock PCSX2X6 0.2.22 AppImage, two independent profiles/SRAM/dongles, copied shared read-only CHD, distinct Unix-domain PINE sockets, cheats/patches disabled. Fresh boots, no save states, no guest writes, no input automation. Every sampled row passed 8 original instruction anchors and running status. Non-atomic read-only PINE samples, approx 0.25 s. 232 samples per cabinet per corrected pair. Each emulator was terminated at the end; no OOM kill.

| Revision | PCB | selector | flags | source | TX len field | mode | final 16-bit counter | time s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| JP | 1 | 0 | 0x01 | J1 | 55 | 2 | 2388 | 65.25 |
| JP | 2 | 1 | 0x01 | J1 | 55 | 2 | 2378 | 65.26 |
| EX | 1 | 0 | 0x01 | U1 | 55 | 2 | 2324 | 65.15 |
| EX | 2 | 1 | 0x01 | U1 | 55 | 2 | 2329 | 65.15 |

Both corrected PCB2 selectors became 1 before flags initialized (JP 20.95s, EX 20.74s). Both producers advanced after ~25s. Both ports were zero, worker handles ffffffff, both RX length fields zero. Expected PCB2 flags 0x09 did not appear. Native role init branch EX 0x25e2a0 / JP 0x25e420 reads selector, ORs 0x08 for Lady; service role-change notification ORs 0x80, not 0x08. Investigate original transport initialization path and missing native UE PCB availability; do not assert cause before tracing. No automatic LINK ON 2, gameplay, or writable relay test in this run.

## Packet differences

JP packet header is J1, EX U1 (original code/data plus live source observations). Original TX framing loop matches after network-code relocation (EX 0x25d4e0..0x25d5d4, JP +0x180). Game-layer source TX EX 0x75b170, JP 0x75b370; RX EX 0x75a970, JP 0x75ab70; context EX 0x75b970, JP 0x75bb70. ACK source byte 5, expected sequence byte 6, receiver context +0x4e and +0x4d. Shared pure codec validates zero prefix, sum8 (1 + payload bytes), lengths and exact revision header. JP codec is static/synthetic qualification only. Existing EX paused relay remains EX-only. Standard launcher reports read-only startup readiness; it never selects writable Cobra relay.

## Utility usage

Stop both emulators and back up original SRAM. Use only a local verified ELF for the intended revision. Example (paths are placeholders):

    python pine_link.py --cobra-prepare --revision jp --elf CBRLOAD-JP.elf original-sram.bin
    python pine_link.py --cobra-prepare --revision jp --elf CBRLOAD-JP.elf original-sram.bin --pcb 2 --output lady-sram.bin

Output must not exist. Utility creates a new file, never changes input. It does not identify source SRAM revision or language; use SRAM from the same verified cabinet environment. It cannot enforce emulator-side file locking. Configure each emulator to use its own independent writable copy. Existing assignments recognized; duplicate assignment resolver implemented as pure function, not automatic launcher orchestration.

## Tests and remaining acceptance gates

Five SRAM and three pure packet tests executed locally against exact committed blobs; all eight passed. Startup monitor tests ported/expanded but not run in this session, complete repository clone unavailable due DNS. Full suite, Windows, retail live multiplayer, prolonged stability, native Lady init, automatic LINK, JP/EX cooperative gameplay, production profile schema and files, and safe continuous relay all remain unqualified. Stock PINE 0x00..0x0f has no pause/resume/frame-step operation, and its command batching is not an atomic EE transaction. A running guest can race host reads/writes. Establish ownership/safe publication and bounded recovery before enabling automatic writes.

This branch is based on current main rather than the diverged prior startup-readiness branch; the latter's monitor was ported additively. Do not merge as production support.
