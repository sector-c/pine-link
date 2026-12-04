# PiNE.READER: stock Cobra EX/JP IOP TX observation

Date: 2026-11-30. This is a **read-only diagnostic**, not a working card-reader connection.

## Actual unmodified PCSX2x6 evidence

The user's original PCSX2x6 v0.2.22 Linux Qt AppImage was independently cold-booted with Cobra EX and JP in private disposable profiles. No emulator binary, game media, dongle, or original SRAM was altered. The EX service CARD READER-WRITER TEST still displayed CARD R/W LINK ERROR; JP was observed during normal initialization without claiming a service-menu pass.

Through stock PiNE.SOL/PINE Read32, 2 MiB IOP snapshots were captured at the uncached alias 0xBC000000..0xBC1FFFFF. A RAM region was found to gain consecutive Sanwa packets over time, and the final bytes were independently compared with the original PCSX2x6 ACUART TX log.

### EX result

- Initially no packet history at IOP 0x05B400.
- Four, then five valid initialization packets (command 0x10), then six valid eject packets (0x80) appeared at the same location over successive snapshots.
- **All 93 consecutive bytes matched the emulator's original 93-byte UART TX log, byte for byte**.
- The stock emulator logged **zero RX bytes**; the original service test still failed with CARD R/W LINK ERROR.

### JP result

- Separate original JP assets, independent PINE socket and writable private SRAM.
- Five valid initialization frames found at the observed IOP address 0x05B400.
- **All 45 consecutive bytes matched the JP PCSX2x6 UART TX log**, also with **zero RX bytes**.
- This was an observation of original boot TX, not a JP service read/write or saved-card test.

**Important:** 0x05B400 is an observed, dynamically written region, NOT a documented peripheral endpoint or stable queue. It can be reused or moved during reset. The observer searches for a unique packet sequence rather than trusting the address, and NEVER writes to the discovered memory.

## Deeper original IOP RPC contract

Disassembly of the original Cobra rw.c ELF32/MIPS IOP IRX confirms:

- RPC 0x11 initializes the UART.
- RPC 0x12 sends the reader initialization sequence.
- RPC 0x13 invokes UartWriteSeq(buffer, size) and returns its received RPC buffer pointer.
- RPC 0x14 calls acUartRead(sbuf, 256), stores its read count as ONE BYTE at the start of the RPC reply, copies the bytes after that count, then returns the reply buffer pointer.

A replacement must enforce a safe maximum length that fits the one-byte count. The number 256 cannot be represented as a full count there.

**Correction to our initial pointer hypothesis:** The loaded MIPS code does not, by itself, prove that the registered SIF callback table can be safely located or redirected. Nine later EX IOP snapshots during service navigation, plus faster snapshots around boot, found no plain 32-bit references to the four identified handler entry addresses. The embedded module image also occupied a transient loader area that was subsequently reused. Do not guess a callback-table address or hot-patch the MIPS code.

## Implementation

A new read-only command, tools/cobra_iop_tx_observe.py, now:
- Uses exact Cobra EX/JP fingerprints and a pinned PiNE.SOL connection.
- Scans a complete 2 MiB snapshot for at least two adjacent checksum-valid initialization frames; rejects ambiguous matches.
- Validates and deduplicates later framed commands in an append-only candidate buffer.
- Fails closed if the buffer is replaced, shrinks, or changes already-recorded bytes.
- Labels all JSON outputs reader_response_verified=false. No RX or actual reader connection is inferred.
- Never patches game code, writes guest memory, or starts an external card process.

Usage from repository root:

    python -m tools.cobra_iop_tx_observe --snapshot /private/early.bin /private/later.bin
    python -m tools.cobra_iop_tx_observe --pine /path/to/pcsx2.sock --seconds 10
    python -m unittest -v tests.test_cobra_iop_tx_observe

**8/8 synthetic observer tests passed.** The exact GitHub source blobs match the locally tested bytes. The observer was also exercised against privately captured real EX and JP RAM snapshots. Private raw IOP snapshots, copyrighted game executables, device media, and emulator builds are not included in GitHub.

## Remaining decisive requirement

The TX byte history is useful research evidence, but to remove CARD R/W LINK ERROR the stock game must actually receive data and correct state. The missing stock PCSX2x6 ACUART device has no RX FIFO interface that an ordinary PINE client can feed directly. We still need a safe, guest-owned RX interception point, bounded reply data, VM generation handling, and a proven quiescent installation boundary before writing guest instructions or pointers.

The next code phase should prototype the one-byte-count RPC reply and generation-tagged mailbox **offline**, then verify the active guest RPC owner during a narrowly instrumented test. No default automatic insertion or real card write is authorized by this stage.
