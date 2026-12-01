# PiNE.READER: Cobra JP (CBR1) live research qualification

**Date:** 2026-11-30. **Platform:** stock, unmodified PCSX2x6 v0.2.22 Linux; disposable original Cobra JP game and reader profiles. **Status:** experimental and opt-in, not general native Windows qualification.

## Result

A fresh Cobra JP session was detected as `cobra.jp` and selected by its exact executable fingerprint. The original IOP acUartRead/acUartWrite layout matched the Cobra EX UART ring, while the JP EE write-source opcode fingerprint was independently checked against the running guest (JP source `0x00CF6470`, not the EX `0x00CF6270`). The owner-safe bridge attached only with an initially empty IOP receive ring and observed the original C1231LR `0x10` initiation.

The guest's service menu reached **RPS: 30 30 30 / TEST START**, without CARD R/W LINK ERROR. Two consecutive service-menu operations in the same emulator session each issued genuine dispenser (`0xB0`), card write (`0x53`, 80-byte frame), readback (`0x33`, 77-byte framed reply with the 69-byte original card body), and eject (`0x80`) commands. The menu returned to **RPS: 30 30 30 / TEST START** without a verify error after both operations.

The reader saved two independent 69-byte synthetic test card files. Both were byte-for-byte equal to the original game-issued writes and subsequent readback, SHA-256 `d992765ad7ad4745855bbb557a22ba149a815cb71c13a00f10571c335be648ab` in this test. No player card data is included in the research package.

A cooperative SIGTERM detached the reader bridge with zero EE queue-cursor writes, zero reader-status overrides, zero synthetic status enquiries, zero pending responses or requests left in the old bridge.

## What is implemented

- Separate EX/JP `.protocol` reader-capability declarations with `enabled`, `adapter`, and `guest_memory_writes`; an exact fingerprinted adapter registry remains the second authorization gate.
- Revision-specific EE MIPS opcodes and staging source for authentic write-frame recovery. No guessed EX relocation is accepted without a JP code match.
- Revision-specific reader status queue, verified initial IOP RX cursor, and strict handshake marker.
- Per-revision card state isolation: existing EX cards remain in `slot-N/cards`, JP cards use `slot-N/cobra.jp/cards`.
- Windows TCP/PINE and Windows AF_UNIX native reader paths have **code-level/mock tests only**. Windows PCSX2x6 native reader qualification is still pending, including JP.

## Limitations

A stock PINE status poll cannot atomically prevent a GUI Reset from racing an in-flight guest-memory write. Unannounced attached resets remain unsafe; use a managed shutdown/detach path. This result does not claim physical motor timing accuracy, arbitrary emulator version compatibility, shared card storage between revisions, or automatic native Windows pass. Game/media/BIOS/SRAM contents are not redistributed here.
