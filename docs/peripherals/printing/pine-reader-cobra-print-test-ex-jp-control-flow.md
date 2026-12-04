# Cobra EX/JP PRINT TEST: native preflight and failure-message path

**Research status (2026-11-30):** Static analysis of supplied original EX and JP EE instruction snapshots and a read-only 11 MiB EX EE memory dump from stock PCSX2x6. No EE writes, no printer-state override and **no successful live PRINT TEST** are claimed. The latest failed service-menu screenshot shows `RPS: 30 30 30` and `CARD R/W ERROR`.

## Verified service-test locations

These are game *virtual* addresses, not host addresses. Do not use the familiar normal gameplay card-composition routine at EX `0x002F1090` as a substitute for tracing the PRINT START handler.

| Purpose | EX address | JP address | Evidence |
| --- | --- | --- | --- |
| PRINT TEST control/state dispatcher | `0x002FDE30` | `0x002FDFB0` | 13/16 initial words equal |
| Service-test state jump-table data | `0x0058F070` | `0x0058F270` | `lui/addiu` address in dispatcher; EX table dumped |
| Dispense preflight and `0xB0` packet constructor | `0x002EC730` | `0x002EC8B0` | 13/16 initial words equal; `0xB0` immediate independently checked |
| Internal reader operation state getter | `0x002EA8A0` | `0x002EAA20` | native `lw ...($gp)` |
| Card position getter (R) | `0x002EA8B0` | `0x002EAA30` | native `lw ...($gp)` |
| Reader error getter (P) | `0x002EA8C0` | `0x002EAA40` | native `lw ...($gp)` |
| Reader status getter (S) | `0x002EA8D0` | `0x002EAA50` | native `lw ...($gp)` |
| Error-message formatter | `0x002FD0B0` | `0x002FD230` | native instruction comparison, error string references |
| PRINT TEST COMPLETED message | `0x002FE3A0` | `0x002FE520` | 12/16 initial words equal |

The JP displacement is **code +0x180** for the listed routines only; the string and table data location for this sequence is **+0x200**. The GP-relative variable offsets also differ (+0x10 in the JP load instructions), so a global address translation must not be guessed from either rule.

## EX state table: actual words from read-only EE memory

The EX jump table at `0x0058F070` contains these 11 state destinations:

| State | EX target |
| --- | --- |
| 0 | `0x002FE550` |
| 1 | `0x002FDE7C` |
| 2 | `0x002FDEA0` |
| 3 | `0x002FDF38` |
| 4 | `0x002FDFDC` |
| 5 | `0x002FE1F8` |
| 6 | `0x002FE270` |
| 7 | `0x002FE294` |
| 8 | `0x002FE32C` |
| 9 | `0x002FE3A0` |
| 10 | `0x002FE48C` |

At EX `0x002FDE50`, the game loads the state via `lw $2,-0x6A64($gp)`, rejects values >= 11, and dispatches through this table. At `0x002FDE7C`, the first actionable stage calls the dispense helper `0x002EC730`. This is upstream of the `0x7C` text-print request.

## Exact EX dispense preflight

The original unmodified code at `0x002EC730` performs these checks:

1. Consult its *internal* reader operation state through the value loaded from `-0x6C00($gp)`. A non-idle/pending operation does not start another dispense.
2. Check current card position via `-0x6C08($gp)`. If it is not ASCII `'0'` (`0x30`, no card), store internal error/state `0x0F` rather than send a dispense.
3. On an allowed path, construct the checked STX request with opcode `0xB0` at EX EE staging `0x00CFD570`, calculate its XOR checksum using `0x002ED190`, and set internal operation state `0x0C`. Serialization onto the IOP UART occurs later; this constructor does **not** itself prove a `0xB0` UART transmission.

JP performs the same construction at `0x002EC8B0` with staging `0x00CFD770`.

**Important:** The displayed `RPS: 30 30 30` only establishes three *displayed status bytes*. It does **not** establish the separate internal operation state, a fresh status timestamp, or that the test's state machine advanced into the dispense stage. Do not patch the displayed values to claim printer success.

## Error text provenance

The EX error formatter starting at `0x002FD0B0` reads the game-side P and S status getters and selects messages for recognized byte values. In its fallback path at `0x002FD264`, it uses literal `CARD R/W ERROR` (string `0x0058E918`). A separate branch displays `CARD R/W LINK ERROR` (string `0x0058E8E0`), and another string at `0x0058E7E0` reads `PLEASE TURN OFF TEST SW`. These are actual byte strings found in EX EE memory and cross-referenced to service code.

In particular, **P=0x30 and S=0x30** select this generic fallback: `0x30` is not among the six P error values explicitly handled, and S is not `0x35`. Thus the screenshot showing `RPS: 30 30 30` plus `CARD R/W ERROR` does **not** mean the reader firmware reported an error. It means the game invoked the error display *while its displayed hardware bytes were idle/normal*. The internal controller state, the print-test step, or timing are more informative than the error text itself.

The displayed generic error does **not** by itself prove whether the original firmware replied with an error, whether the in-game state was stale, or whether an unrelated condition aborted the menu.

## What the previous captured test does and does not prove

In the prior Cobra EX run, the trace contains 34 valid `0x7A` font transfers (28 reconstructed from independently checked EE bytes), 46 `ENQ`s, and no `0xB0` or `0x7C`. The **last logged transport event** is the ENQ status response to a final `0x7A` at ~178.926 seconds of that trace. The actual screenshot of the failure was obtained in the same exercise, but the trace does not provide an uninterrupted post-PRINT START window.

Thus absence of `0xB0` is a fact about the bounded capture, **not yet a qualified conclusion that the game never attempted dispense after the error**. A future full test must keep the owner bridge active through failure and several seconds afterward.

## Next decisive, non-invasive live test

In a fresh disposable EX boot with the *hub-leased single PINE client*, record at ~10–20 Hz during menu entry, PRINT START and error:

- Native print state from `-0x6A64($gp)` (EX) / `-0x6A54($gp)` (JP).
- Internal reader operation state from `-0x6C00($gp)` (EX) / `-0x6BF0($gp)` (JP).
- Position, P and S from the adjacent getter locations (EX `-0x6C08/-0x6C0C/-0x6C10`; JP `-0x6BF8/-0x6BFC/-0x6C00`).
- Every outbound command ID, length and checksum result, including `0xB0`, `0x7A`, `0x7C`, together with resulting ACK and native status response.
- The exact frame/time the display changes to generic `CARD R/W ERROR`.

Before reading GP-relative data, independently determine the original guest's `$gp` value from a trusted ELF register-info/CPU-state source. **Do not invent a GP base** or write to the guest. Preserve the exact EX/JP executable fingerprint and attached VM generation; no reset during a lease.

If state never advances to 1, debug the service-menu input or state-selector gate. If state reaches 1 but `0xB0` is absent, inspect the controller-state and position checks. If `0xB0` appears, inspect the host bridge's ACK/ENQ reply timing and card-head progression. Do not make PDF/PNG export part of this qualification.

## Follow-up: live EX preflight / UART stall captured through actual PRINT START

**Additional controlled evidence (2026-11-30 Arizona; UTC 2026-12-01):** Two separate isolated fresh EX emulator boots reproduced `CARD R/W ERROR`. On the first, the owner trace stayed attached until several seconds after PRINT START. On the second, the *same single pinned PINE connection* sampled verified guest EE data approximately every 75 ms **alongside** the UART owner. No second simultaneous PINE writer, guest-code patch, status override or injected printer-success reply was used. The separate original PCSX2x6 `ACUART:TX` log independently corroborates the transmitted command counts.

**GP provenance limitation.** A post-error read-only EE snapshot contains one uniquely matching adjacent 32-bit R/P/S triple `30 30 30` at EE `0x0059B2E8/0x0059B2E4/0x0059B2E0`, which correlates with the native getter code's offsets to yield GP candidate `0x005A1EF0`. At this alignment the op-state getter points at `0x0059B2F0` and the service-test stage at `0x0059B48C`. Their **observed runtime transitions follow the original handler's branch structure**, but GP itself was not captured directly from the CPU register. Treat the base as a well-supported runtime inference restricted to this EX build, not a universal revision constant.

| Second-boot trace (seconds from diagnostic start) | Native op | PRINT TEST stage | R / P / S |
| --- | --- | --- | --- |
| Immediately before PRINT START | `0x00` (idle) | `0` | `30 / 30 / 30` |
| `99.648` | `0x0C` | `2` | `30 / 30 / 30` |
| `99.799` | `0x0D` | `3` | `30 / 30 / 30` |
| `99.876` | `0x0F` (internal error) | `4` | `30 / 30 / 30` |

This **rules out** the earlier theory that the PRINT TEST stage never advanced or that the reader was already busy at the moment PRINT START was pressed. It entered the dispense preflight and reached op `0x0C`. That constructor explicitly writes an STX `0xB0` request at EX `0x00CFD570`, calculates its checksum, then marks the operation pending; the game therefore **attempted to dispense internally**. It does *not* establish that `0xB0` was serialized to the IOP UART.

The second fresh run recorded **34 complete `0x7A` font registrations**, **46 ENQs** and **zero UART `0xB0` or `0x7C` frames** before, during and after PRINT START. The original emulator UART log yields the same counts. After those 34 complete fonts, the log holds **only 17 bytes of an unfinished 81-byte `0x7A` frame for slot `0x20` (32)**. The diagnostic outgoing parser had already been holding its three-byte header `02 4F 7A` **before** the PRINT START click. The font bitmap *source* was captured in EE staging earlier, but the final on-wire registration had not completed.

After the failure, the original guest's queue cursors were observed through a separate **read-only** PINE session, once the UART owner had disconnected:

| Cursor / state | Observed value |
| --- | --- |
| IOP TX consumer | `127` |
| IOP TX producer | `10` |
| IOP TX capacity | `256` |
| Undrained IOP TX bytes, modulo capacity | **139** |
| EE outgoing producer | `403` |
| EE outgoing consumer | `394` |
| EE producer/consumer difference | **9** |
| IOP RX producer / consumer | `403 / 403` |

The IOP TX cursor pair remained unchanged during two observations separated by two seconds. **Do not interpret the EE queue difference as nine known data bytes or claim a decoded B0 frame from that queue; its underlying storage contents were not validated here.** The native IOP TX stream's incomplete font frame and nonadvancing consumer are independent evidence of a transmit-side stall.

### Engineering consequence

The next qualification gate is **original IOP UART TX draining and the EE-to-IOP send scheduler**, not more arbitrary printer-status emulation, a PNG renderer, or the game service-menu input. Confirm why the original transmitter stops mid-`0x7A`, whether the IOP UART hardware-ready/interrupt condition is never satisfied, and whether the original send queue can progress under stock PCSX2x6. Preserve the original TX consumer and EE queue ownership while investigating. Never advance cursor values or force `R/P/S` to success without establishing the corresponding guest-side state and generation fences.

This experiment still **fails PRINT TEST**; it does not qualify genuine `0x7C` printing or the released portable hub reader.

## Successful live Cobra EX PRINT TEST using PINE-only IOP code repair (2026-12-01)

**Status: actual original EX service PRINT TEST reached `PRINT TEST COMPLETED` three times on stock PCSX2x6 v0.2.22** (two executions on one fresh boot; one on an independently restarted fresh boot). The emulator executable was not rebuilt or modified; no `.pnach` file was used.

### Original IOP transmit routine and exact guarded edit

The original code at IOP `0x05EF84` drains up to **16 bytes per invocation** and expects hardware transmit-empty interrupts to resume. In PCSX2x6 v0.2.22, those interrupts never arrive. The original IOP code itself can be changed **via PINE guest-memory writes**, after the existing original-code, process-epoch and fresh-cursor checks:

| IOP virtual location (PINE alias) | Original 32-bit instruction | Verified replacement |
| --- | --- | --- |
| `0xBC05EFAC` | `0x24080010` (`addiu t0,zero,16`) | `0x240800FF` (255) |
| `0xBC05EFC8` | `0x24030010` (`addiu v1,zero,16`) | `0x240300FF` (255) |
| `0xBC05F05C` | `0x29020010` (`slti v0,t0,16`) | `0x290200FF` (255) |

Increasing the first **two** constants raises the direct transmit limit; increasing the **third** preserves the original function's meaning of nonempty transmit capacity after the larger burst. The original 256-byte UART ring can hold at most 255 queued bytes; the modified original send routine cannot exceed that capacity in one invocation. This is a strictly guest-side **IOP instruction** workaround, not a modification to PCSX2's hardware registers or binary and not a protocol forgery.

In the live fresh-boot experiment, all three original instructions matched the expected MIPS words *before the first write*. The same PINE client wrote all three replacement words, read them back, and retained sole guest writer ownership for packet and response traffic. Original emulator UART logs still contained **zero IIR handler reads**. The original TX ring nevertheless drained and genuine print commands became visible.

### Genuine service-test command and display evidence

| Original command in on-wire guest TX | First successful PRINT START |
| --- | ---: |
| `0xB0` dispense | 2 |
| `0x78` printer control | 2 |
| `0x53` magnetic write | 1 |
| `0x7C` text print (frame sizes **210** and **41** bytes) | 2 |
| `0x80` eject | 1 |
| Native print-test stage | Reached **9**, then returned to 0 |
| On-screen completion | **PRINT TEST COMPLETED / PLEASE CHECK CARD PRINTING / PLEASE TAKE CARD** |
| On-screen `CARD R/W ERROR` | **Not observed** |

The completed run was repeated after the previous output was cleared, generating the same original print commands and native stage 9 completion. On a **separate fresh-boot** experiment, the research reader used the same **four-enquiry** busy-to-complete print status sequence as PiNE.READER's shipped `C1231LR` model, rather than its earlier three-enquiry simplified model. Cobra again displayed **PRINT TEST COMPLETED**, reached stage 9, and returned normally. This removes the status-timing mismatch as a blocker for the actual service print path.

### Production integration and constraints

The EX-only module `research/loco/stock_uart_tx_budget.py` guards all three source instruction words and performs one PINE word-write batch, with mandatory readback. The existing hub-owned reader connection enables it automatically for **authorized Cobra EX** `--reader-auto` sessions. The supervised standalone research owner also enables it under its existing experimental `--disposable-guest-writes` switch. During the lease, the exact patched words are repeatedly rechecked; module reload, guest reset, conflicting patch and partial commit cause a fail-closed bridge fault. No original IOP TX consumer/producer cursor is written.

- **JP was originally excluded.** Follow-up **live JP CBR1 verification on 2026-12-01** independently matched the three IOP TX instructions and surrounding UART code. The guarded JP profile is now enabled in the same PINE-only workaround; see [JP card-menu live qualification](../reader/pine-reader-cobra-jp-card-menu-qualification.md). This explicit test, not an EE address-shift guess, authorizes JP.
- **No packaged hub end-to-end test or Windows live PRINT TEST yet.** The successful live tests used a PINE-only research owner and isolated reader model with the bundled printer's 4-ENQ timing. Hub integration is code-staged and guarded, not independently proven across every lifecycle.
- **Guest code stays changed until the IOP module unloads / VM restarts** in this experimental implementation. Safe no-reset code restoration requires a separate execution boundary; do not pretend that disconnecting PiNE.LINK atomically undoes an instruction patch.
- Do not treat a `0x7C` capture as a calibrated image: the CTA renderer still requires coordinate calibration. Print acknowledgement and a lossless PNG are independent workflows.
