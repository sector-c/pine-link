# PiNE.READER: unmodified PCSX2x6 IOP TX/RX RPC bridge candidate

Research checkpoint, 2026-11-30. **Not installed or functional in a running Cobra game.** This is a source-level prototype to reduce risk before any guest write. It does not alter the PCSX2x6 executable, launch a user-owned cabinet, or write a game card.

## Source-backed reasons for this design

Actual original Cobra EX `rw.c` IRX MIPS disassembly registers four SIF RPC callbacks:

| RPC | Handler | Original contract |
|---|---|---|
| 0x11 | `init_uart` | Configure underlying serial adapter |
| 0x12 | `init_rw` | Compute BCC and send **9-byte initialization frame followed by 0x05 ENQ**, bypassing tx_rw; return NULL |
| 0x13 | `tx_rw` | Forward guest-supplied bytes to `UartWriteSeq`, return RPC buffer pointer |
| 0x14 | `rx_rw` | `acUartRead(sbuf, 256)`, return one byte of count followed by received data, return RPC buffer pointer |

The source `test_th` function creates **four SIF server descriptors inside its own stack frame** and passes addresses at frame-relative offsets `0x50`, `0x98`, `0xE0`, `0x128` to `sceSifRegisterRpc`. It enters `sceSifRpcLoop` with a queue at `$fp+0x20`. Thus a pointer-only interception would need to prove **the live thread stack frame, descriptor lifetime, callback ownership and queue generation**. Merely discovering relocated handler code is not enough. Previous EX snapshots did not find plain relocated callback pointers; do not fabricate them or install to a guessed address. The original IRX memory image and its loader area may be reclaimed.

For reference, stock PCSX2x6 booting **EX and JP** exposes original outgoing Cobra card-reader frames in IOP RAM through stock PINE. The final EX 93 bytes and JP 45 bytes match their respective original ACUART UART logs exactly, but **zero RX bytes** occurred and EX READ/WRITE TEST still reported CARD R/W LINK ERROR. This packet-history address is not a stable device queue; TX observation does not provide an RX path.

## Offline candidate ABI: `loco/iop_ring.py`

A 576-byte mailbox, shared between one future IOP callback producer/consumer and the external host, with:

- bytes 0..3: magic `PIRD`
- offset 4: format version `1`
- offset 8: nonzero guest generation
- offset 12: nonzero session token
- offset 16 / 20: TX producer head (IOP) / consumer tail (host)
- offset 24 / 28: RX producer head (host) / consumer tail (IOP)
- offset 32: guest-only fault bits; offset 36..63 reserved
- bytes 64..319: bounded TX ring, 256 bytes
- bytes 320..575: bounded RX ring, 256 bytes

The Python model validates magic, version, generation, token and unsigned counter differences before every operation. It prevents partial publication when a queue is full and publishes data before advancing its head. It models the original one-byte RX reply: **255 bytes maximum per RPC**, so 256 bytes become two reads of 255+1. Host writes to live PINE or any actual IOP memory are deliberately absent.

**Limitations:** PINE is not an atomic shared-memory bus. Model-level ownership and ordering are not proof of real EE/IOP cache coherency, ABA prevention across reset, scheduling fairness, safe write timing or no guest underflow. Session generation must be tied to a real emulator VM reset/boot and not inferred from repeated matching fingerprints alone. Nothing in the ABI authorizes a live write.

## Real MIPS-I guest handler code: `research/loco/iop_rpc_bridge.c`

A freestanding little-endian MIPS-I/R3000 candidate exports `pine_init_rw_rpc`, `pine_tx_rpc` and `pine_rx_rpc` with the original callback signature. The init callback queues the original ten bytes **02 07 10 00 00 00 31 03 25 05** and returns NULL as Cobra's original init_rw does. The TX/RX callbacks return the original request/reply pointer. Only intercepting 0x13 and 0x14 is insufficient because init_rw bypasses tx_rw. When the mailbox pointer, generation, token or header do not match, it returns without consuming any queue. The three loader-owned globals default to zero so an uninitialized binary is fail closed. Fault bits detect TX overflow and impossible RX counter differences.

`tools/build_iop_rpc_bridge.py` cross-compiles and links the original **project-authored** C source with Clang/LLD as a MIPS-I binary, requiring `-G0` to eliminate IOP global-pointer assumptions and refusing unresolved relocations or unsupported origins. The linker origin is a **hypothetical test address**, not memory reserved in a stock process. No build output is auto-installed.

### Offline test commands

From the project root with Python 3 and an optional LLVM MIPS target:

```sh
python -m unittest -v tests.test_iop_ring tests.test_iop_bridge_build tests.test_cobra_iop_tx_observe
python -m tools.build_iop_rpc_bridge --output /tmp/pine-iop-bridge-offline --origin 0x100000
```

**28/28 isolated tests pass:** 8 TX history tests, 13 mailbox tests, 2 real MIPS toolchain build/refusal tests, and 5 native C callback execution tests using the same source compiled for the host. The latter validate original init+ENQ byte sequence, callback return contracts, stale-token fail-closed behavior, TX backpressure and RX 255+1 splitting. LLVM compiled the shim at two independent hypothetical IOP origins; both linked without undefined symbols or runtime dependencies. The updated three-entry-point binary size is **984 bytes** at hypothetical origin 0x100000. These tests are independent of a real patched or stock emulator running the new shim.

## Original YACardEmu reader over simulated mailbox: PASS

An additional test used the **original YACardEmu C1231BR C++ reader implementation** compiled as a separate child process with only unrelated host integrations stubbed. The process opened a real Linux PTY connected through PiNE's original Unix-domain socket/PTY transport. The candidate Python mailbox model produced Cobra's actual `init_rw` sequence, including the **0x05 ENQ**. The real C++ backend replied:

```text
Reader response: 06 02 06 10 A1 30 33 03 B7
Simulated original RPC 0x14 response: 09 06 02 06 10 A1 30 33 03 B7
```

The `09` is the single-byte payload length that Cobra expects from the `rx_rw` callback. The native reader's response frame passed the original Sanwa checksum decoder. The result demonstrates actual external reader logic and PTY transport can be joined to the *simulated* mailbox API. **It does not run the new MIPS shim inside a real emulator, nor is it a full YACardEmu executable or actual service-menu PASS**.

`tests/test_iop_real_reader_optional.py` runs this end-to-end-subsystem test when `PINE_READER_YACARDEMU_MODEL_BIN` points to an existing, separately built original C1231BR harness; otherwise the test skips, so the public suite requires no proprietary or third-party executable.

The latest test runs: **29/29 pass with the supplied reader-model harness**, and **28 pass + 1 deliberate skip** without it.

## Required live qualification gates

1. Confirm correct active SIF RPC server descriptor ownership. The `test_th` descriptors are stack-local and registered by `sceSifRegisterRpc`; their actual active process/thread generation and lifetime must be verified rather than inferred.
2. Establish an original-game-authorized guest execution pause/quiescence boundary. A stock PINE connection is **not** a pause lease, and IOP instruction-cache invalidation on memory write does not make an arbitrary hot-patch safe.
3. Reserve a verifiably unused guest memory region with ownership and reset lifecycle, and prove the original SIF reply buffer's true size before any RX data writes.
4. Validate active callback replacement or reversible guest-owned hook under a disposable, isolated VM with a bounded launch/rollback strategy. No retroactive rollback of executed unknown code.
5. Only then exercise real PiNE.READER/YACardEmu RX commands and require Cobra's original EX/JP **READ/WRITE TEST** to stop producing CARD R/W LINK ERROR.
6. Verify card write/read/eject persistence, 2-cabinet independence, and no unintended writes to game/dongle/SRAM originals.

**Current status:** We have actual game-side TX observation and validated offline RX queue/shim prototypes, **not a working unmodified-emulator card-reader connection**. Keep PR #39 draft and automatic activation disabled.

Related: [stock EX/JP TX observer](pine-reader-stock-iop-tx-observer.md) and [stock IOP locator](pine-reader-stock-iop-interception.md).
