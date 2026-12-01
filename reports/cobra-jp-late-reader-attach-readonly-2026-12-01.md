# Cobra JP: late PiNE.READER attachment feasibility, read-only live experiment

**Date:** 2026-12-01. **Scope:** stock, independently launched
PCSX2x6 v0.2.22 Linux AppImage, original Cobra JP CBR1, separate disposable
emulator settings and Xvfb screen. The already-running original project
cabinet was left untouched. This experiment used **PINE Read32 only**.
**No reader model, PINE guest writes, IOP patch, UART ACK or card file**
was introduced into the sampled guest. The disposable process exited
normally after the last snapshot.

## Why late startup needs more than the first init packet

`research/loco/stock_uart_bridge_probe.py:StockUartBridge.try_attach()`
currently admits an IOP TX producer of `0` or `9`, treating the latter
as the single original 9-byte `0x10` init frame when its bytes match.
`OwnerBridge.try_attach()` additionally requires both RX ring cursors
to be exactly zero and unmodified original IOP code. This was designed
for **fresh guest boot**, not joining an already-running reader service.

The transmit consumer counter is independently owned by the guest's
original UART sender. Because the ring is circular, a previously sent
`0x10` frame can still be readable in TX RAM when TX producer equals
TX consumer. Recognizing its bytes does **not** establish that Cobra
still expects a reply. Conversely, a response may still be timely
before the original game's timeout, even when TX consumer advanced.

## Live snapshots after booting the guest *without* a reader

| Elapsed from isolated PCSX2 launch | Original IOP globals | TX consumer / producer | RX consumer / producer | Observation |
|---|---|---:|---:|---|
| ~14 s | Not initialized / fingerprint not loaded | N/A | N/A | Too early for UART admission |
| ~27 s | Initialized `0x004E2111`; exact five `acUartRead` code words matched | `9 / 9` | `0 / 0` | First 9-byte `0x10` still visible in TX buffer |
| ~41 s | Original code still matched; unpatched three TX-budget words | `45 / 45` | `0 / 0` | Five adjacent 9-byte `0x10` init frames in TX history |
| ~56 s | Same verified original state | `45 / 45` | `0 / 0` | Counters unchanged for at least 15 s |

The observed EE reader queue's first three words at the supported JP
addresses remained zero throughout these read-only samples. Producer
and consumer globals were unchanged across immediate double reads at
each stable snapshot, but these are **not atomic** paused-VM captures.
No second attached PINE client or simultaneous model was used.

**Interpretation:** the original game retries initialization for a
bounded period. A PiNE.LINK process that arrives during that period
could potentially observe a **new** original `0x10` request and join
its existing callback exchange. We have **not** proven that a writer
can safely attach to those retries or that Cobra will accept a late
ACK/ENQ. After the final retry, no new `0x10` was observed in the
15-second window; neither an intact TX buffer nor zero RX counters
is evidence that the game's high-level reader state remains recoverable.

## Feasibility matrix

| Scenario | Assessment | Reason |
|---|---|---|
| Emulator open, Cobra not yet initialized | Already supported | Start PiNE.LINK before the next game cold boot |
| Cobra early boot, original init retries ongoing | Promising, unqualified | New `0x10` packets were observed; callback acceptance and attachment lifetime remain to be tested |
| Cobra menu after init retries have stopped | Unproven / likely needs game-driven re-init | Merely answering a stale TX packet cannot re-arm an already-completed game state transition |
| Same-process GUI Reset while reader writes | Unsafe | PINE has no atomic reset fence; earlier stock reset experiments crashed |
| Windows late join / combined cabinet relay | Not qualified | Windows reader guest writes and combined Cobra pairing still have separate gates |

## Safe implementation progression

1. **Read-only observer:** after verifying the exact EX or JP game
   fingerprint, emulator process generation, original UART structure
   and guest VM state, establish a baseline of TX/RX cursors. Capture
   a newly incremented TX producer on repeated snapshots; verify
   the complete newly sent `0x10` frame and subsequent ENQ, without
   replaying any bytes from the initial cursor position.
2. **Guest-side timing evidence:** separately observe the original EE
   reader initialization/timeout and reply state. Show that a callback
   is actually waiting and no competing reader owns RX/EE queues.
   TX activity alone is insufficient.
3. **Restricted writer admission:** only after a witnessed, live
   retry and exact original IOP code/epoch guards should the single
   hub-leased writer attempt the original ACK and status. Bound the
   interval and fail closed if the consumer cursor, process token,
   IOP module code, VM state or EE queue changes unexpectedly.
4. **End-to-end disposable qualification:** test start PiNE before
   guest, during retries, and after retries; test EX and JP separately.
   Require original service-menu RPS status, real `0xB0` dispense,
   `0x53` magnetic write, `0x33` readback and `0x80` eject before
   calling late attachment functional. Do not promote a stale ACK
   or print-source file alone to a successful connection.
5. **After-retry recovery:** reverse-engineer whether the original
   game has a *native* service-menu or gameplay action that calls
   RPC `init_rw` again. Only then consider an opt-in in-game retry
   path. Do not inject synthetic initialization into an arbitrary
   initialized VM or advance ring consumers.

**Result:** live read-only feasibility evidence supports a
**synchronization-on-new-retry** prototype. This experiment did not
implement late reader attachment and did not alter the enabled reader
behavior in `main`.
