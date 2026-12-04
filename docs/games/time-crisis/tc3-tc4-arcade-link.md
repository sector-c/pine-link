# Time Crisis 3 / Time Crisis 4 arcade link (experimental)

2026-12-04. Linux, two PCSX2x6 v0.2.22 VMs over PINE.

## Why the hub said "unknown TC3 arcade CRC"

Every System 2x6 game reports the PINE identity `('nm000xx', '00000000', '')`.
The CRC is always zero, so it cannot tell builds apart. These titles are now
recognised by instruction fingerprints read from the loaded game:

| Game | Build | Fingerprint words (EE address = word) |
|---|---|---|
| TC3 | JP `NM00012` | 0x20807C=3042003F, 0x100300=0C09444C, 0x100308=0C09324C, 0x24CAA8=90256C38, 0x251178=0C08201C |
| TC3 | EX `NM00012E` | 0x20833C=3042003F, 0x100300=0C094DE0, 0x100308=0C093BE0, 0x24F0F8=902596D8, 0x2537C8=0C0820CC |
| TC3 | US `NM00012U` | 0x20829C=3042003F, 0x100300=0C094B54, 0x100308=0C093954, 0x24E6C8=90258B38, 0x252D98=0C0820A4 |
| TC4 | `NM00032` / `NM00032U` (same TC4LOAD) | 0x365C94=0C0D90B0, 0x365CA4=0C0D9088, 0x364370=27BDEC40, 0x5AAC00..0C = "May 11 200620:50" |

All words were checked against the TC3LOAD / TC4LOAD files; the EX words were
also read live. The hub now logs `EXPLICIT_LINK_AVAILABLE ... Time Crisis 3 [EX]
recognised; link with: pine_link.py --tc3-link A B` instead of an
identification issue. TC3 arcade pairing requires the explicit link command.

## TC3: use

1. Two PCSX2x6 instances, each with its own settings/data folder, PINE slot
   and SRAM file. Same dongle region on both (JP+JP, EX+EX or US+US).
2. On exactly **one** instance: Controller Settings > JVS Controls > Cabinet
   settings > tick **Link as 2P (right side)**. Verified live: it sets I/O
   bit 0x80 in the word TC3 reads for LINK AS (I/O board type 2), so that
   cabinet becomes LINK AS 2 (RIGHT) / Wesley.
3. TEST MODE > CABINET must be LINKED (factory default).
4. `python pine_link.py --tc3-link <PINE endpoint A> <PINE endpoint B>`
   (any order; it waits for both games to boot).

What it does: identifies the region on both, checks LINK AS is 1 + 2, patches
the node getter on the LINK AS 2 VM to report i.LINK node 1 (restored on
exit), then delivers each new checksum-valid 3 x 492-byte TX group once into
the peer's receive ring.

## TC3: live result (EX pair)

* Link object 2 -> 3 and global link 1 -> 3 on both within 2 s; node 1 on the
  LINK AS 2 VM.
* Coin on both: SELECT GAME MODE shows LINK PLAY mirrored on the two sides.
  Shooting LINK PLAY on both -> COOPERATE WITH YOUR PARTNER -> linked stage 1
  intro (each cabinet shows its own character) -> AREA 1 START on both.
* 6,913 groups each way, link state 3 throughout; node getter restored on stop.
* Not exercised: play past AREA 1 START (software renderer at ~40% speed),
  JP and US pairs (same code path, addresses confirmed by an earlier loopback
  test), Windows, and `elf=boot.elf` boots (fingerprints are of the loaded
  TC3LOAD, so they should match).
* A first prototype that re-sent the latest group whenever the queue was empty
  froze both games at the mode select; delivering each group exactly once
  fixed it.

## TC4: status

Fingerprint only. TC4 links over UDP (192.168.0.1/.2, port 8020) through an
AN986 USB-Ethernet adapter that PCSX2x6 does not emulate, so the game never
opens a socket and there is no native traffic to relay. Its LINK AS is I/O bit
0x40 (JVS Push4) latched at boot. A relay needs a datagram-list injector plus
ping/keepalive emulation (see TC4-LINK-PROTOCOL.md section 7); not built.
