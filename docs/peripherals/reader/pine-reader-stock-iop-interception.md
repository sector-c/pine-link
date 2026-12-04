# PiNE.READER: stock PCSX2x6 IOP guest-driver interception research (read-only)

Date: 2026-11-30. Genuine, user-supplied **unmodified PCSX2x6 v0.2.22** Linux Qt AppImage and original Cobra EX (NM00021), in fresh isolated, disposable arcade profile. No changed emulator binary, original game/CHD, security dongle, or source asset. The temporary SRAM and emulator settings were copied. Original assets were not modified.

## Correcting the interception model

The stock ACUART implementation has no `NM00021` external reader handler. Guest TX is logged and discarded if `s_device` is null. In `ACUART::Read16`, receive data defaults to 0, and `ACUART::Read16` for LSR indicates no buffered RX data. This is **not an actual null reply routed through PINE**; PINE is an independent request/response memory-access interface, not a UART packet hook. Injecting bytes through a regular socket alone cannot modify the stock ACUART device's RX FIFO or signal its interrupt.

However, the stock emulator's existing PINE protocol calls `memRead8/16/32/64` and `memWrite8/16/32/64` for guest memory. IOP memory is accessible from the EE/PINE side through mapped KSEG aliases, making **guest-only serial-RPC interception** plausible without changing the emulator executable.

## Live, stock-emulator address test: PASS

PINE identity showed NM00021, VM running. Probed only guest IOP/EE virtual mappings, without accessing raw host process memory:

| PINE virtual address | Actual result |
| --- | --- |
| `0x1C000000` | Returned all zeros during this test |
| `0x9C000000` | Nonzero IOP RAM contents |
| `0xBC000000` | Same nonzero IOP RAM contents |
| `0x80000000` | Nonzero EE code data |

A complete read of the 2 MiB IOP via PINE `0xBC000000..0xBC1FFFFF` took ~0.4 seconds. It contained the original IOP kernel, `acuart` and `UART_driver` identifiers, and the original card `rw.c` IRX with MIPS symbol table. A stock PCSX2x6 memory read is sufficient to locate this code; no rebuild or patched serial handler is needed **for observation**.

### Resident functions

An embedded relocation-capable ELF32/MIPS IOP module was found at IOP RAM offset `0x062000`. Its `.symtab` identified native functions and their offsets. Independently matching the MIPS prologues with the **relocated, resident** module located its loaded executable text at `0x063D30` in a later, stable snapshot:

| Function | IOP offset | PINE KSEG1 alias |
| --- | --- | --- |
| `UartWriteSeq` | `0x063DBC` | `0xBC063DBC` |
| `init_uart` | `0x063FB8` | `0xBC063FB8` |
| `init_rw` | `0x064058` | `0xBC064058` |
| `tx_rw` | `0x0640CC` | `0xBC0640CC` |
| `rx_rw` | `0x064120` | `0xBC064120` |
| `bcc` | `0x063EF0` | `0xBC063EF0` |
| `test_th` | `0x06421C` | `0xBC06421C` |

**Do not hardcode those addresses in production.** They are observations from this EX profile and may vary across resets, JP, or emulator versions. The resident `rw.c` code was not yet loaded in one earlier snapshot; the locator failed closed until a later stable snapshot matched. PINE snapshots are not atomic pause leases. No live instruction hook was attempted.

### Original SIF RPC services confirmed from the module

The unmodified MIPS `test_th` routine calls `sceSifRegisterRpc` with:

- `0x11`: `init_uart`
- `0x12`: `init_rw`
- `0x13`: `tx_rw`
- `0x14`: `rx_rw`

`tx_rw` calls `UartWriteSeq`. `rx_rw` calls `acUartRead`, then copies the received count/data to the RPC reply buffer. These are specific guest-level interception points, **above the missing stock ACUART device**. PiNE.READER could potentially replace `tx_rw`/`rx_rw` with a bounded, guest-resident shared-memory queue and communicate with its existing external YACardEmu service through PINE. Timing, thread ownership, buffer contracts, reset/reload handling, and exact service-menu behavior remain to be proven.

### Reversible write test: PASS, but NOT a code-patching qualification

Using a disposable live Cobra EX guest, a single byte in a nonexecuted embedded `rw.c` debug symbol was:

1. Read as `0x72` at PINE `0xBC062CB1`;
2. Changed to `0x52` by PINE Write8;
3. Re-read as `0x52`;
4. Restored to `0x72`;
5. Re-read as the original `0x72`.

**No executable instructions were modified.** The PCSX2x6 `IopMem.cpp` source invokes `psxCpu->Clear` after ordinary IOP RAM writes, so it does have an IOP recompiler invalidation mechanism. That does **not** ensure that patching a currently executing instruction is safe: PINE writes occur in an independent server thread, and stock PINE offers no guest execution pause lease, compare-and-swap, or transactional installation.

## Follow-up implementation gate

1. Build a **read-only versioned/relocation-aware locator** (a source-only implementation and four synthetic tests were produced in the session) and observe both EX and JP during the original service menu. Reject unknown revisions and changing generations.
2. Analyze the `0x11..0x14` SIF RPC signatures and map the specific EE callers and shared buffers. Compare reader TX/RX requirements, reply sizes, and timing with the real YACardEmu backend.
3. Investigate whether a **guest-owned quiescent installation point** exists. Do not blindly write MIPS instructions into a running IOP.
4. Prototype a **fail-closed guest-memory RPC bridge** only in a disposable profile, with unique tagged queues, generation checks, bounded waits, rollback-on-failed-preinstall (not rollback after unknown guest execution), and no external emulator killing.
5. Revisit Cobra EX **CARD READER-WRITER TEST -> READ/WRITE TEST**. Eliminate `CARD R/W LINK ERROR` using the actual stock emulator plus guest bridge before making automatic attachment a default. Then test JP, card write/read/restart and multiple cabinets separately.

**Status:** Stock-emulator IOP inspection and reversible data access are proven. A functioning stock-emulator card-reader interception is **not yet implemented**. Keep PR39 in draft, and do not claim a passing service-menu reader test.
