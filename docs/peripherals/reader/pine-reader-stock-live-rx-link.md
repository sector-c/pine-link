# PiNE.READER: genuine Cobra EX reader connection through **stock** PCSX2x6

Experiment date: 2026-11-30. Original PCSX2x6 v0.2.22 Linux Qt AppImage, original Cobra EX (NM00021), private test SRAM/dongle, isolated Xvfb and per-test virtual cards. No PCSX2x6 executable, guest instructions, game media, or original files modified.

## Key result: connection passes; card operation still fails

A PINE Write8/Write32 **data-only** bridge has now been executed with the actual **unmodified PCSX2x6 binary**, a real running Cobra EX guest, and a separate native C++ reader-model process using the original GPL-2.0-or-later YACardEmu C1231LR `CardIo.cpp` / `C1231LR.cpp` state machine (unrelated logger, printer, HTTP/INI/serial host services stubbed).

No patched ACUART C++ code, MIPS instruction patch, SIF RPC handler replacement, or custom emulator executable was needed. The original software ACUART TX/RX rings were reachable through PINE in mapped IOP RAM.

- TX queue: IOP `0x05B400`, 256 bytes, guest consumer/producer at `0x05FF58/0x05FF5C`.
- RX queue: IOP `0x05B500`, 512 bytes, guest producer/consumer at `0x05FF68/0x05FF6C`.
- UART globals at `0x05FF40`, with initialized marker `0x004E2111`; acUartRead MIPS code itself loads the producer and consumer counters and advances the consumer.
- The host reads new guest TX bytes from the original ring, sends them through PiNE's ordinary Unix-socket/PTY transport to the original YACardEmu reader model, stages incoming bytes in the original guest RX data buffer with batched PINE Write8, then **commits the RX producer counter with one PINE Write32**.
- In the first smoke test a one-byte `0x06` ACK was consumed within 0.2 seconds (guest RX consumer changed 0→1), confirming that the guest actually reads this queue.

### Actual live initialization

With **C1231LR** the stock game sends `02 07 10 00 00 00 31 03 25`, receives ACK `06`, sends ENQ `05`, and receives `02 06 10 30 30 30 03 25`. The running game reaches its original service menu.

With **C1231BR**, the first ACK/response exchange also works, but the original game repeatedly polls the BR position/status frame `02 06 10 A0 30 30 03 B5` and remained on a black display for the bounded test. Therefore **LR is the preferred Cobra EX research candidate**, not a fully qualified final device model. The same data-only bridge has not yet been run live with the JP game executable.

### Actual READ/WRITE TEST service result

On the original unmodified stock EX:
- No reader: `READ/WRITE TEST`, `RPS: 0 ff 0`, **`CARD R/W LINK ERROR`**, `PLEASE TURN OFF TEST SW`.
- C1231LR with active PiNE RX/TX bridge: **`RPS: 30 30 30`**, **`TEST START`** and **`EXIT`**. The LINK ERROR is gone.
- After selecting **TEST START**, Cobra issued a real `0xB0` card dispensing command, the YACardEmu model ACKed it and gave `02 06 B0 30 30 33 03 86` during the running operation. The test ended at **`CARD R/W ERROR`**. There were no saved card files in the trial.

**Classification:** authentic, game-accepted card-reader link **YES** for EX under the disposable test profile. Complete card dispense/write/read and durable Psychogun Card support **NOT YET**. The stock game advanced further than in the original negative-control service test. These findings are not claimed for unmodified JP or Windows.

### Tested bridge and safeguards

The first slow byte-at-a-time TX polling prototype fell behind on Cobra's larger `0x7A` font/print command. A corrected prototype initially used one batch of 64 PINE Read32 operations to sample the full 256-byte TX ring; this reached service-menu TEST START and advanced into the dispenser operation. A **subsequent optimized version** samples only the newly available aligned TX words, to reduce copying/races. This last optimization passed all 14 focused regression tests, but **the full live service-menu run has not yet been repeated with this exact optimized version**. Guest RX Write8 operations remain staged before a final producer-index write.

New source `research/loco/stock_uart_bridge.py` is **opt-in** and performs checks before writing:
1. Explicit `--experimental-guest-writes`, Linux local Unix socket and exactly supported original Cobra EX/JP executable fingerprint.
2. Pinned existing PINE connection and matching original IOP `acUartRead` instruction words, global marker, pointers, capacities and bounded cursors.
3. Only the original RX data ring and its producer index can be written. No emulator process is launched, changed or terminated by this bridge.
4. Refuse unknown/moving layout, stale pinned connection, unexpected late attach, missing reader socket, oversized response or insufficient RX capacity. Never silently replay a failed guest write.
5. A non-atomic guest PINE snapshot can still race with guest execution. **Same-process VM reset detection and lifecycle authorization are not yet qualified**. Do not enable by default or distribute as general stock emulator support.

Example, when the independent PiNE.READER YACardEmu backend is already serving a Unix socket **before Cobra reaches initialization**:

```sh
python -m research.loco.stock_uart_bridge \
  --pine /path/to/pcsx2.sock.29301 \
  --reader-socket /path/to/pine-reader/run/slot-01.sock \
  --experimental-guest-writes --seconds 90
```

This is a standalone research command for a disposable profile. PiNE.LINK's ordinary `python pine_link.py` remains unchanged. There is no automatic integration or general reader compatibility claim.

The new **14 synthetic bridge regression tests** cover PINE data-only TX/RX transport, init and status responses, ring wraparound, staged write-before-publish, disconnected/stale reader, unverified emulator code/layout, late attach rejection, ring overflow and reset during publish. They passed locally. This is in addition to earlier PiNE.READER/LoCo and read-only IOP research tests; it is not a claim that the complete repository-wide suite or CI passed.

## Remaining work

1. Diagnose the C1231LR virtual dispenser and `0xB0` command lifecycle; compare original game status conditions and what disposable blank card or dispenser state it expects.
2. Validate repeated reads/writes including actual game-issued card data, file hash, eject, restart and Pair Play with separate cabinet media.
3. Qualify the actual unmodified YACardEmu **full executable** (not just its original reader-model C++), JP executable, Windows, VM reset, resource ownership and high-throughput transport.
4. Remove fixed offsets by dynamic versioned, relocation-aware symbol/IOP code evidence before general plug-and-play activation; ensure production-safe quiescence and non-atomic PINE race handling.
5. Retain PR #39 **draft** and leave default auto-attachment disabled.

Related: [Cobra service-menu negative control](../../games/cobra/cobra-service-reader-qualification.md), [stock IOP research](pine-reader-stock-iop-interception.md), [native reader model](pine-reader-native-model-roundtrip.md).

## 2026-11-30 live B0 follow-up

Subsequent tests verified that Cobra's original IOP UART RX consumer actually consumed both eight-byte B0 status replies. Separate experimental changes to C1231LR's completion timing, repeated-B0 behavior, and reported card position did **not** clear `CARD R/W ERROR`; no card write/read occurred. Read-only EE disassembly identified the game's B0 status-check path. See [B0 service-test continuation](pine-reader-stock-b0-service-continuation.md). The stock link remains qualified only up through TEST START, not through a complete card operation.
