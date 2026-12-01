# PiNE.LoCo transport audit: Cobra UART to external reader

Scope: source-only feasibility finding. No live card-reader or Windows named-pipe test is claimed.

## Confirmed source paths

**Maintained PCSX2x6** (PS2Homebrew-arcade/pcsx2x6, master):

- `pcsx2/DEV9/ACJV.cpp` has `ACJV::SetGameId`, called on game boot, which invokes `ACUART::SetupGameHandler(gameid)`; therefore registering `NM00021` reaches the intended in-emulator call path. This is source verification, not a compiled build.

- pcsx2/DEV9/ACUART.cpp has actual 16550 UART register emulation, calls
  ACUARTDevice::TxByte for writes and ACUARTDevice::RxByte for reads,
  reports HasData in its line-status register and supports interrupt delivery.
- pcsx2/DEV9/ACUART_GLUE.h defines ACUARTDevice with Reset, Init,
  TxByte, RxByte, Tick and HasData hooks.
- pcsx2/DEV9/ACUART_GLUE.cpp SetupGameHandler recognizes NM00001
  (Ridge Racer V) and NM00010 / NM00015 (Battle Gear 3 variants), but
  **not Cobra NM00021**. There is therefore no qualified stock Cobra
  device handler in the inspected source.

**iMAS-related forks** (PeanutNeko):

- YACardEmu-imas README describes a Windows named-pipe endpoint
  at \\.\pipe\imas and 9600 baud, no parity for THE iDOLM@STER.
- YACardEmu-imas Includes/SerIo.cpp really creates a duplex Windows
  named-pipe **server** via CreateNamedPipeA; its pipe path handles
  Win32 ReadFile / WriteFile, with PeekNamedPipe for input availability.
- The inspected pcsx2x6-imas master ACUART.cpp is a different,
  simplified implementation for Ridge Racer V and Battle Gear 3; it
  **does not show a named-pipe transport**. Its README also does not
  describe the emulator-side pipe client. Another branch or binary
  revision may have implemented it, but that has not been established.

Consequently, documentation for the YACardEmu pipe **does not prove**
that the inspected PCSX2x6-imas source can connect to it, and no claim
of working Cobra integration can follow from those files alone.

## Preferred next implementation

1. Design an **opt-in generic external ACUARTDevice** in PCSX2x6,
   rather than adding a game-specific Cobra patch. The existing
   ACUARTDevice hooks are an appropriate low-level seam.
2. Gate attachment by exact game/revision identity and an explicitly
   enabled local reader configuration. Ensure normal ACUART games
   and existing PCSX2x6 behavior remain unchanged by default.
3. On Windows, connect as a named-pipe **client** to a separate
   YACardEmu process with a unique endpoint per cabinet; on Linux,
   use an explicitly configured local Unix-domain socket/PTY adapter.
   No public TCP listener and no implicit cross-cabinet card sharing.
4. Keep transport byte-exact, asynchronous and bounded. Preserve
   serialized byte order, RX readiness, interrupts, partial reads,
   reconnect/reset behavior and safe shutdown. Do not reframe
   host UART traffic at the emulator layer.
5. PiNE.LoCo should manage per-cabinet reader instances and card
   files only after the upstream transport has a verified cold-boot
   exchange. The protocol-derived GUI reports connectivity from
   real reader responses, not mere process/pipe existence.

PINE's normal EE memory access is not a substitute for an exposed
DEV9 UART device interface. The offline decoder in PR39 is only a
diagnostic and storage foundation.

## Qualification gates

- Record host TX and emulated reader RX with timestamps across a
  fresh Cobra EX boot, and separately JP. Check checksum, ACK/NAK,
  ENQ polling and status transitions.
- Compare service test CARD R/W settings under read-only inspection.
  No changes to original security dongles, SRAM or card dumps.
- Only after exact revision/model identification, qualify new card
  issue, multiple save cycles, cold restart, safe ejection and
  independent Pair Play cards.
- Keep all experiments local and reversible. Never silently import
  GPL source into PiNE.LINK's PolyForm-licensed tree.

Sources:
- https://github.com/PS2Homebrew-arcade/pcsx2x6/blob/master/pcsx2/DEV9/ACUART.cpp
- https://github.com/PS2Homebrew-arcade/pcsx2x6/blob/master/pcsx2/DEV9/ACUART_GLUE.h
- https://github.com/PS2Homebrew-arcade/pcsx2x6/blob/master/pcsx2/DEV9/ACUART_GLUE.cpp
- https://github.com/PeanutNeko/pcsx2x6-imas/blob/master/pcsx2/DEV9/ACUART.cpp
- https://github.com/PeanutNeko/YACardEmu-imas/blob/master/Includes/SerIo.cpp
- https://github.com/PeanutNeko/YACardEmu-imas/blob/master/readme.md
- CTA research FND-04-003 and docs/setup/PHASE04-CARDLESS.md
