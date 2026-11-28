# Time Crisis II USA i.LINK relay recovery — 2026-11-27

## Original disc and executable

User-supplied split archive extracted to a raw Mode 2/2352 CD image, 737930592 bytes. SHA-256: 5105b936b3d9518559ccedc11ce6e547504207e2e08bddeea080636c45c9f524. ISO9660 file extraction used sector payload offset 24, 2048 bytes per sector. SYSTEM.CNF identifies SLUS_202.19, VER 1.00, NTSC. ELF size 3789604; SHA-256 4083da84f2b5f02fde91771a1f5a5cef676ca4c2da663581049b4f33cd53f899. PCSX2 XOR CRC D5D560FF, independently confirmed via live PINE. ELF entry 0x00100008; PT_LOAD VA 0x00100000, file offset 0x1000; startup initializes GP 0x00484270 (matches .reginfo).

## Shared Namco transport

Compared against original US TC3 (SLUS-20645). ILDRV.IRX is byte-identical, 18139 bytes, SHA-256 60328d93faa063dfadcc30fed3c4b252e1e3551201685fb55148bb6327498e2e. ILINK.IRX differs (142989 vs 141493 bytes; TC2 SHA-256 4577481f5e0fa02e72b5acfbfb07fd0835db366d5c97f989e3db24839c1f76c4). ILSOCK.IRX differs (14761 vs 14953 bytes; TC2 SHA-256 c6a47d400dd027b8054903b08927f0d558159101a7554cbc2584c1d534ea23fa). TC2 has IOPRP224.IMG rather than TC3's IOPRP234.IMG. This demonstrates shared communication design, not identity of the entire engines.

Found i.LINK sample and nmILsocket diagnostic strings, followed EE cross-references to ring consumer 0x214BA0, receive worker 0x214D70, frame exchange 0x2152C8, checksum verifier 0x215348..0x2153B0, sender framing 0x2153D8..0x2154A4, send wrapper 0x215558. The 0x1EC-byte record stride, 3 records/group, sequence byte 1 (0,1,2), byte 2 initialized to zero, checksum seed 1 and summed bytes 2..490, checksum byte 491, and 64-entry ring mask 0x3F match the TC3 relay contract.

| Field | TC2 address | Evidence |
|---|---|---|
| TX | 0x01A18E40 | 0x2153E4/0x2153E8, 0x215580/0x215584 |
| RX | 0x01A1A940 | 0x214D8C/0x214D90 and 0x214BEC/0x214BF0 |
| producer | 0x00481A48 | GP-0x2828, store 0x214E10 |
| consumer | 0x00481A4C | GP-0x2824, store 0x214D20 |
| queued count | 0x00481A50 | GP-0x2820, increment 0x214DDC, decrement 0x214D10 |
| readiness | 0x019C8BF8 | object dispatcher at 0x1AEFA8 (table 0x4465B8), transition store 0x1AED88; caller 0x1A8E00 checks return value 3 |
| published node | 0x00481A94 | GP-0x27DC, getter call 0x2152E8 and store 0x2152F0 |
| node getter | 0x002AB454 | 0x2AB448..0x2AB454 loads node and masks 0x3F in return delay slot; original 0x3042003F, same node-1 replacement 0x24020001 |

Readiness is a game object word, not TC3's GP-relative variable. It is a diagnostic read, not written by PiNE.LINK. Existing registry and relay engine unchanged; use exact TC2 revision, five code signatures and original node word. No cross-title or cross-region interoperability claim.

## Live stock PCSX2 validation

PCSX2 v2.9.129 Linux, two distinct Xvfb displays, independent emulator config and memory-card directories, separate UNIX PINE sockets. Direct raw BIN boot succeeded (CUE launch was rejected). Audio fell back to null; dual emulation ran below full speed at times. Read-only boot checks matched PINE identity and all five signatures. The first VM in Arcade mode had readiness 1, node 0, and three changing valid 1476-byte transmit snapshots. Both VMs passed ready checks.

Ran the existing v0.3.2 supervisor, persistent transport, RingRelay and NodeSession for 35 seconds using the candidate TC2 profile. Both assigned nodes 0/1; both reached state 3 at group 33 and entered LINK menu, displaying left (Keith) and right (Robert). No extra memory writes beyond existing relay and node binding. Results:

| Direction | Groups published | Distinct group digests | States |
|---|---:|---:|---|
| A to B | 1666 | 1505 | 1, 3 |
| B to A | 1723 | 1457 | 1, 3 |

3389 groups (10167 records, including repetitions). Publication is not proof of consumption. After orderly stop, PINE confirmed both original getter words 0x3042003F, native IDs 0, readiness 1. No extended combat or physical comparison claimed.

## Regression and provenance

The existing v0.3.2 local runtime sources matched Git blob hashes at commit 3edd7997eeef782120824c94075fddfcac297993: pine_client.py 3ad3ec04ac44e174b98110467c418f8fb12f8b0a; pine_link.py 8ac2324a4bbcd0982a47be68fbc1d0039317a8e8; protocol_registry.py 89cda2495f4478b03646effd77d901a05b22bc33; engines/ee_ring_relay.py 9cd59acf9e6c24c307ab4dd6e0618b0b076e2b60; engines/node_binding.py e9f3d369d0eb9665506899d0b1b993a0a8055e53; virtual_nodes.py 05ef380e9a0e88e38446a742a65a144f29d83d82.

CLI listed all three supported profiles without issues. Ten tests executed with python -m unittest discover -s tests -v in the local scratch tree: three TC2 tests, three JP tests, four persistent transport tests; all passed. The other 41 existing tests were not present in this scratch tree and not rerun. Candidate profile tested with the exact same executable fields, packet configuration and timing; only evidence notes revised for repository. No game binaries or assets included. Windows, gameplay accuracy, long sessions, transitions and complete campaigns remain open.

## Additional linked Story Mode test

A second bounded 65-second session selected LINK on both VMs and Story Mode on the first. Both loaded the opening cinematic, and post-stop captures showed the same subtitle and scene on both. Readiness states 0, 1, 2 and 3 were observed in both directions, returning to 3 after loading. A->B published 2577 groups (2494 distinct sampled digests); B->A published 2650 groups (2452 distinct). Total 5227 groups. The relay exited normally, and independent PINE readback confirmed both original getter words 0x3042003F and native node IDs 0; readiness was 0 in both during the cinematic. This verifies linked story entry, not combat or frame-accurate synchronization.
