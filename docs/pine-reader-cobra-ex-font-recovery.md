# Cobra EX printer font staging: verified PINE-only recovery

**2026-11-30 research, experimental.** This work uses a disposable Cobra EX
(NM00021, CBR2 Ver. B) profile, the supplied stock PCSX2x6 Linux build, and
the unmodified guest code. No game artwork or card payloads are distributed.

## What the game sends

Cobra uploads original custom monochrome glyphs using Sanwa command `0x7A`:
81-byte wire frame = 7-byte control/header (including the glyph slot),
72 bytes of 24×24 one-bit image, ETX and XOR checksum. Repeated uploads may
replace a slot; a slot is *not* an ASCII code point.

The original EX guest has two independently observed MIPS builders around
`0x002EB430` and `0x002EB63C`. They write a complete font packet to
EE `0x00CED570` before the IOP UART emits it. The new
`stock_uart_font_source.FontSampler` verifies eight original MIPS words,
proactively samples that exact buffer, double-reads each newly observed frame,
checks its structure/checksum, and caches it by slot. A corrupted IOP TX frame
is replaced only when the slot, first 20 bytes and last 10 bytes match a
**recent verified source packet**. Otherwise the bridge retains its existing
fail-closed/NACK behavior. The cache is generation-local and discarded at
guest session invalidation.

## Controlled observations

Initial live trace: 34 font transfers; 28 needed UART-log-assisted recovery
because the non-atomic original IOP TX ring had overwritten 20–48 middle
bytes. This diagnostic log was used **only** in the old experimental baseline.

Follow-up live trace with proactive EE sampling: 32 distinct source fonts
were cached from unmodified guest memory; 28 damaged frames were recovered
without **any** emulator-log lookup and forwarded as valid packets. A separate
post-capture comparison of the first 79 host requests against the emulator's
original TX log found byte-for-byte agreement for every request. In that
experiment there was no `oracle_recovery` event.

This qualifies the **font packet provenance and reconstruction** in the
controlled EX trace. It does **not** qualify the printer's completion
sequence, card-position states, visual output, general gameplay, or
unmodified Windows PCSX2x6.

## Safety / scope

- No PINE socket is created for font sampling; the hub's pinned client is reused.
- The sampler makes **EE reads only**, after original guest fingerprint/epoch
  verification; no EE writes, IOP cursor ownership overrides or guest patches.
- The original owner bridge is still responsible for bounded IOP RX
  publication, session-generation fencing, shutdown and cleanup.
- JP is deliberately excluded until its font constructors and staging area
  have been independently observed. The existing magnetic-card path remains
  untouched; packet recovery is restricted to checked EX font frames.
- Font capture is transient; no achievement artwork, glyph bitmap, magnetic
  track contents or player details are written to diagnostic logs.
- A complete PRINT TEST pass still requires observing the actual card
  transport and printer command/status sequence. An early PRINT START
  attempt while the final font upload was incomplete ended in
  `CARD R/W ERROR`, which is **not** evidence of a printer-specific failure.
