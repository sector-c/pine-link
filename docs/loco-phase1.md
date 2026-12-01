# PiNE.LoCo phase 1: read-only Sanwa framing and local card storage

Status: **experimental foundation only**; no live Cobra card reader, no PCSX2x6
serial bridge, no claim that Cobra progression can yet be written or restored.

## Motivation and provenance

Cobra EX (NM00021) stock PCSX2x6 v0.2.22 lacks a game-specific UART
handler (CTA FND-04-003). Prior isolated EX logging captured ten complete
02 07 10 00 00 00 31 03 25 frames and five
02 06 80 00 00 00 03 85 frames. These are independently recognized
as command 0x10 (initialize, argument 0x31) and command 0x80 (eject
candidate) by the Sanwa-style wire format. Capture is **not** a
successful response or full reader compatibility test. The EX/JP distinction
remains essential; these fixtures are EX-only.

Public protocol reference (study only, GPL source not copied):
- https://github.com/GXTX/YACardEmu
- https://github.com/PeanutNeko/YACardEmu-imas
- https://github.com/PeanutNeko/pcsx2x6-imas
- CTA: docs/setup/PHASE04-CARDLESS.md

PiNE.LINK is PolyForm Noncommercial licensed; no YACardEmu GPL code has
been incorporated. License compatibility must be reviewed before any actual
code reuse.

## Implemented

- loco.sanwa: independently written Sanwa framing (STX, count,
  ETX, XOR BCC), command/status decoding and incremental stream parser;
  ENQ/ACK/NAK are recognized. Decoder never sends responses.
- tools/loco_trace.py: strictly local, read-only byte-stream trace
  inspection. Each input line contains space-separated hex bytes with an
  optional TX:/RX: prefix. It does not parse timestamped emulator logs.
- loco.cards.CardStore: explicit raw binary storage, 1-3 complete 69-byte
  track blocks, separate slots 1-8, atomic replacement and prior revision
  backup. This is a generic storage prototype, **not a proven Cobra media
  format**. No card is generated, erased or sent to an emulator.
- Unit tests for known EX packets, fragmented reads, corrupt BCC recovery,
  independent cards and safe rejection of malformed inputs.

Run locally from repository root:

    python -m unittest tests.test_loco -v
    python -m tools.loco_trace --hex "02 07 10 00 00 00 31 03 25"

## Blockers and next bounded experiment

1. Inspect the exact stock PCSX2x6 UART device and the iMAS fork's
   named-pipe implementation; determine whether a plugin can be attached to
   the unmodified emulator, or whether a generic upstream interface is
   required. PINE memory read/write alone is **not** assumed to provide a
   UART bus endpoint.
2. On disposable EX and JP profiles, run read-only UART command tracing
   through cold boot and the CARD R/W service test (no device writes).
   Preserve direction, frame boundaries and timestamps, compare signatures.
3. Build a **separate** GPL YACardEmu process for controlled local tests,
   rather than embedding it in PiNE or using real cards. Validate
   ACK/ENQ/polling, reader model, mode and printing commands.
4. Only after successful baseline: implement an opt-in device transport,
   test card issuance/read/write in isolated sandbox media, and then
   verify save/restart/load and independent Pair Play cards.
5. Keep LINK multiplayer protocols, stock original media, security dongles,
   SRAM and existing cabinets unchanged until this transport is qualified.

Release gate: no user-facing "card reader connected" indicator until a
reader transport is established and a genuine game-side status exchange
is captured. Offline frame parsing is *not* connectivity.
