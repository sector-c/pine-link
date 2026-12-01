# Cobra EX blank-card insertion: live CHECK CARD DATA investigation

## Scope

Cobra EX CBR2, unmodified PCSX2x6 v0.2.22 under Linux virtual display; disposable game and card paths, stock Cobra service menu CHECK CARD DATA. Empty reader inventory: no registered `card.bin.N` files. Experimental candidate reader code was attached to the real game UART through PiNE.LINK. This result is **not** a live qualification of the subsequently committed `main` implementation or of Cobra JP/Windows.

## Reproduction and evidence

The earlier bundled reader model returned `RPS 30 30 34` indefinitely on a read without a card. A first blank fallback instead returned `31 31 30` immediately; the user reproduced this on Windows JP and Cobra remained at PLEASE INSERT CARD.

The Linux EX test invoked the original `0x33` card read command (frame `02 09 33 00 00 00 30 31 30 03 08`) and then observed genuine guest ENQs (`05`). The candidate worker's wire log:

```text
02 09 33 00 00 00 30 31 30 03 08 -> 06
05 -> 02 06 33 30 30 33 03 05
05 -> 02 06 33 30 30 34 03 02
05 -> 02 06 33 30 30 34 03 02
05 -> 02 06 33 30 30 34 03 02
05 -> 02 06 33 31 30 33 03 04
05 -> 02 06 33 31 31 33 03 05
05 -> 02 06 33 31 31 30 03 06
```

R/P/S are reader position, error, and operation status. The crucial insertion candidate is `31 30 33`: a card at the read/write head, no error, operation still running. The read error (`31 31 33`) follows separately, and only later does the operation complete (`31 31 30`).

After that exchange, the game no longer displayed PLEASE INSERT CARD; its CHECK CARD DATA menu showed `RPS 31 31 30`. This demonstrates recovery to the menu with an unrecorded blank card, **not** successful player-data validation or automatic player registration.

## Reference implementation comparison

YACardEmu `Includes/CardIo.cpp` handles `0x33` with a distinct WAITING_FOR_CARD path and moves the card to READ_WRITE_HEAD when inserted. If the selected track is empty, it calls `SetPError(READ_ERR)`. `SetPError` latches the P error and stops the running command, while the operation-status register is cleared separately; this makes a transitional running status plausible. The candidate status timeline is a reproduction of observed compatible behavior, not proof of physical Sanwa motor timing.

## Mainline changes

- Blank stock is automatically inserted only for an explicitly selected `blank` card or an inventory without registered cards. An existing inventory without selection remains waiting.
- Initial read/busy/wait replies are preserved rather than jumping immediately from WAITING to completed error.
- On insertion, `R=31,P=30,S=33` precedes `R=31,P=31,S=33` and completed `R=31,P=31,S=30`.
- No magnetic track data is fabricated or registered merely by a blank insertion.
- Regression tests cover both automatic empty-inventory insertion and the existing-card selection path.

## JP CBR1 live A/B/C insertion ablation (2026-12-01)

A second disposable stock PCSX2x6 v0.2.22 instance booted Cobra JP CBR1 Ver. B. The initial JP boot stalled during 0x7A custom-font upload **before** issuing 0x33. A read-only PINE probe of the original JP IOP guest verified the same three original 16-byte transmit-budget instructions as EX, at 0xBC05EFAC, 0xBC05EFC8 and 0xBC05F05C, with matching original UART fingerprint. After enabling the same guarded, guest-owned 255-byte TX workaround for the independently verified JP revision, the owner reported `OWNER_IOP_TX_BUDGET_INSTALLED profile=cobra.jp limit=255` and verified the original reader handshake. The game then issued authentic `0x33` / `05` enquiry traffic in CHECK CARD DATA.

Three separately cold-booted JP service-menu tests held the game, empty inventory, UART patch and initial four waiting/starting status frames constant. Only the post-insertion reply sequence changed:

| Experimental replies after `30 30 33` and three `30 30 34` waits | Visible game result |
| --- | --- |
| `31 30 33`, `31 31 33`, `31 31 30` | **CARD R/W READ ERROR / PLEASE TURN OFF TEST SW** |
| `31 31 33`, `31 31 30` (omit no-error running step) | **CARD R/W READ ERROR / PLEASE TURN OFF TEST SW** |
| `31 31 30` immediately (omit running step) | **Stuck at PLEASE INSERT CARD**, with RPS `31 31 30` |

The final comparison is a controlled negative: successful insertion does **not** require P=0x30 on the first card-present reply, but it **does** require at least one card-present, `S=0x33` running reply before the terminal `S=0x30` result. The shipped three-step candidate conservatively reproduces the fully successful path instead of depending on that minimum.

The expected result for an empty magnetic track is a *read error*, not successful player registration. No numbered player card or fabricated magnetic payload was generated in these experiments.

All JP live variants above used the disposable **instrumented research worker**, not the exact latest GitHub `main` reader file. The mainline UART-budget code independently guards both revisions; qualification of the exact combined mainline snapshot on Windows remains outstanding.

## Remaining qualification

Run the **committed** reader code under the emulator for EX and JP separately, including a fresh empty inventory, and prove game-side return to the service menu. Run registered-card read/write and preservation regressions, and qualify the new path on Windows. A game-side transition in the experimental EX candidate cannot establish these results by itself.
