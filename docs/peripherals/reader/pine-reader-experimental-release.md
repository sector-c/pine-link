# PiNE.READER experimental release: Cobra EX on stock PCSX2x6

**Status:** Disabled-by-default research capability, not general automatic card-reader support.

This release target deliberately does **not** require solving the unannounced PCSX2x6 Reset crash. Only the previously tested stock Cobra EX configuration is supported by the owner-mode bridge. Do not apply the experimental reader to Cobra JP, other game versions, unknown memory layouts, or real player cards.

## What is supported

- An explicitly opted-in, separate `research.loco.stock_uart_bridge_owner` process using original Cobra EX IOP UART rings through stock PINE.
- A separately prepared C1231LR-derived reader socket, with a fresh, isolated virtual-card directory.
- Authentic `0xB0` dispense, `0x53` write, `0x33` readback and `0x80` eject in the tested disposable Cobra EX service menu.
- Owner-preserving IOP RX delivery: no emulator executable modifications, guest instruction patches, EE queue cursor writes or fabricated card bytes.
- Best-effort VM-status observation: pause suspends guest UART traffic; detected VM shutdown or lost VM status invalidates the bridge's pending host traffic and terminates the current session.
- A fresh bridge and reader handshake on the next boot; **no automatic replay** of partial transactions.

## Required opt-in and limitations

The owner bridge requires `--disposable-guest-writes`, absolute local PINE/reader sockets, verified original guest code and UART memory fingerprints, and explicitly bounded timing. Optional identical status coalescing uses `--coalesce-identical-status`.

Neither `pine_link.py` nor ordinary game discovery launches this reader automatically. Do not enable auto-attachment as part of this merge. Game SRAM is neither cleared nor used alone to certify a new guest; PCSX2x6 may retain SRAM when changing between Cobra EX and JP.

**An unexpected GUI Reset while this bridge is attached remains unsafe.** Earlier tests produced SIGSEGV in stock PCSX2x6. A 100 ms PINE status check is *reactive*, not an atomic memory-access barrier. If Reset races an in-progress PINE write, the emulator can still crash.

Use the validated **cooperative reader detach → VM Shut Down → Start File → fresh reader attach and original `0x10` handshake** procedure. See [managed VM restart](pine-reader-managed-vm-restart.md). Never treat a reachable PINE socket or retained SRAM as evidence that the guest is healthy.

## Logging and privacy

The owner bridge logs `OWNER_VM_TRANSITION` (VM state 0 running / 1 paused / 2 shutdown), `OWNER_GUEST_SESSION_INVALIDATED` (counts of discarded pending traffic), and `OWNER_MODE_ATTACH` (qualified peer process). Do not log personal card contents. Shutdown detection discards buffered traffic; it does **not** erase emulator SRAM or previously committed card files.

## Test and release gates

- Local focused tests: source-only VM observer, owner-mode framing, lifecycle guards and native C1231LR two-cycle card persistence.
- Local repository-wide regressions; remote GitHub Actions runs must be checked before marking release checks green.
- Limit merge to disabled-by-default experimental support. Production auto-attachment, arbitrary-reset safety, Windows, Cobra JP, and multiple cabinets remain separate qualification work.
