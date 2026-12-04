# Ridge Racer V Arcade Battle (NM00001): revision fingerprints

Patch: `0002-Ridge-Racer-V-qualify-RRV1-Ver.-A-RRV1-Ver.-B-and-RRV2-Ver.-B.patch`,
applies on top of `rrv-link/0001-…RRV3-Ver.-A…patch`. Offline tests: 27/27
RRV tests pass; the rest of the suite shows the same 9 failures and 6
collection errors as before the patch.

## Compatibility table labels

| Dongle file | Revision | Region | START sha256 | Relay status |
|---|---|---|---|---|
| NM00001-RRV3A.ps2 | RRV3 Ver. A | region 3 (export) | `edeca30be7b6c7d219dfc5ae8dde6ba2ca477a6466398bb29467b63d28741971` | live-tested |
| NM00001-1A.bin | RRV1 Ver. A | Japan | `f6fbbcfe5eaa864bf42f1d0c0ef51a3e849e0ae69e3a23eb99f68ae97c5e2f15` | static match, same addresses as RRV3 A |
| NM00001-1B.bin | RRV1 Ver. B | Japan | `b76a3fe3b39c2eb73b2f59fbd4fa54027132a2725d78db6b3c4bc83b379b46d6` | static match, data +0x180 |
| NM00001-2B.bin | RRV2 Ver. B | export | `c2152d400955b4224d5969d20a7c9653e0367423e6e91ee984918d9b18f90268` | static match, data +0x180 |

Dongle images (whole-file sha256): 1A `47cb9060…aa9b`, 1B `e1c1d31d…a36c`,
2B `e8b6244e…494c`. They are standard 8 MiB PS2 memory card images with ECC
(0x840000 bytes, "Sony PS2 Memory Card Format 1.2.0.0"), the same format as
`.ps2`: rename or point `dongle=` at them directly. `START/` here holds each
extracted START (`tools/ps2card_extract.py CARD OUTDIR` extracts all files).
All revisions load `\RRV1_A.;1` from the disc, so the same `NM00001.iso` is used.

Region evidence: the dongle names (1 = Japan, 2 = export). In the code, the
link start-up stores 1 into settings word +0x40 on RRV3 A and RRV2 B and 0 on
RRV1 A and RRV1 B. "Region 3" for RRV3 is a non-Japan build; whether it is
the US build is not confirmed from the code.

## Link addresses

| Item | RRV3 A / RRV1 A | RRV1 B / RRV2 B |
|---|---|---|
| Init_ilink | 0x227298 | 0x2272C0 |
| Receive thread | 0x227590 | 0x2275B8 |
| Stage / transmit / dequeue | 0x2278B8 / 0x227910 / 0x227A90 | 0x2278E0 / 0x227938 / 0x227AB8 |
| Link service | 0x228040 | 0x228068 |
| Payload build / process | 0x228228 / 0x228988 | 0x2282A0 / 0x228A00 |
| Transport block B | 0x01F2FF60 | 0x01F300E0 |
| Transport state | 0x01F2FF70 | 0x01F300F0 |
| Transmit message | 0x01F32018 | 0x01F32198 |
| Receive ring | 0x01F32204 | 0x01F32384 |
| Producer / consumer | 0x01F7A324 / 0x01F7A328 | 0x01F7A4A4 / 0x01F7A4A8 |
| Node RPC buffer / node cache | 0x00419980 / 0x01F32010 | 0x00419B00 / 0x01F32190 |
| Node word compared (payload +8) | 0x01F0C9F8 | 0x01F0CB78 |
| Active / saved PCB ID | 0x01F0C9FC / 0x01F28BB8 | 0x01F0CB7C / 0x01F28D38 |
| PCB ID in SRAM | +0x38 | +0x38 |

Unchanged in every revision: 0x120-byte datagram (20 + 268), 600-entry ring
with 0x1EC stride, 300-update loss timeout, every structure offset, node-ID
fallback logic. The B builds add a debug-print block to the link service and
one more settings record in the payload processor (game-level only).

## Signatures (13 words each; each START matches exactly one set)

RRV3 A and RRV1 A share the first twelve; RRV1 B and RRV2 B share theirs.

| # | A builds addr | word | B builds addr | word |
|---|---|---|---|---|
| 1 | 0x0022728C | 0x8C629980 | 0x002272B4 | 0x8C629B00 |
| 2 | 0x00227294 | 0x3042003F | 0x002272BC | 0x3042003F |
| 3 | 0x00227620 | 0x0C089BB4 | 0x00227648 | 0x0C089BBE |
| 4 | 0x00227704 | 0x0C089BFA | 0x0022772C | 0x0C089C04 |
| 5 | 0x002277F0 | 0xAE0220B0 | 0x00227818 | 0xAE0220B0 |
| 6 | 0x00227868 | 0x8C622010 | 0x00227890 | 0x8C622190 |
| 7 | 0x002279C0 | 0x0C089B40 | 0x002279E8 | 0x0C089B4A |
| 8 | 0x00227A4C | 0x2843012C | 0x00227A74 | 0x2843012C |
| 9 | 0x00227CC4 | 0xACA823C8 | 0x00227CEC | 0xACA823C8 |
| 10 | 0x00228078 | 0x0C089EA4 | 0x002280A8 | 0x0C089EAE |
| 11 | 0x00228094 | 0x0C089E2E | 0x002280C4 | 0x0C089E38 |
| 12 | 0x002280AC | 0x0C089E44 | 0x002280DC | 0x0C089E4E |
| 13 | 0x002290C0 | RRV3 A 0xAC850040, RRV1 A 0xAE040058 | 0x00229134 | RRV1 B 0xAC440010, RRV2 B 0x2610CB20 |

## Engine change

The relay logic is unchanged. Because all four share serial NM00001, the
engine now picks the revision from the signatures, requires both consoles on
the same revision (mixed pairs refused before any write), and uses that
revision's map. The profile lists all four revisions with their START sha256,
data shift and signatures; `--rrv-link` usage is the same.

Not done: no boot or link run of RRV1 A, RRV1 B or RRV2 B. This container has
no PCSX2x6 install or RRV disc image set up.
