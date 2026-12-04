# Cobra JP CBR1: live player-card transfer and restore qualification

**Test date:** 2026-12-01. **Target:** original Cobra The Arcade JP (CBR1 Ver. B), stock unmodified PCSX2x6 v0.2.22 on Linux/Xvfb, an isolated research C1231LR virtual reader, and the independently guarded three-word IOP UART TX-budget repair installed via PINE only.

**Outcome:** The original JP **TRANSFER CARD DATA** and **RESTORE CARD DATA** service-menu paths completed using a gameplay-created card, including a real in-game backup, restore read/write/print/eject sequence, byte-identical magnetic track and a subsequent **CHECK CARD DATA** read. This closes the previously unqualified JP *service-menu* commands. It does not qualify unrelated gameplay or deployment paths.

## Live sequence

1. **Create a player card in gameplay.** The original game created a 69-byte player card saved in the disposable virtual card directory as `card.bin.1` (test-specific basename, not a fixed API). Subsequent service-menu testing used that saved card, not a fabricated test payload.
2. **Transfer.** Selecting TRANSFER CARD DATA prompted for a card. Inserting the player card caused the game to read, invalidate/print and eject it. The RESTORE CARD DATA menu subsequently displayed **BACKUP DATA : 26/12/02 WED 00:47:49** rather than NO DATA. This timestamp is from the game's in-emulator clock, not a host-side filesystem time.
3. **Negative restore case.** With that backup available, inserting the already invalidated `card.bin.2` caused only a native `0x33` read and `0x80` eject; it did **not** trigger a write. Treat this as a meaningful game-data acceptance distinction, not a virtual reader error.
4. **Positive restore case.** Inserting the original gameplay-generated `card.bin.1` triggered native `0x33` read, `0x53` magnetic write, `0x78` print conditions, **two** `0x7C` print commands, and `0x80` eject. The virtual reader saved a distinct output as `card.bin.6`. The 69-byte restored track was **byte-for-byte equal** to the original gameplay card.
5. **Backup consumption.** The RESTORE menu subsequently showed **BACKUP DATA : NO DATA**. This is consistent with single-use backup consumption after the successful restore operation.
6. **Post-restore check.** The game requested insertion for CHECK CARD DATA; inserting `card.bin.6` yielded `0x33` with the original 69-byte readback, `0x80` eject and a normal return to CHECK START with `RPS 30 30 30`.

The UART log from the positive restore (15:57:18–15:57:19 in the test environment) records a `0x53` write with 72 argument bytes (three controls plus the 69-byte track), `0x78` print-condition commands (6 argument bytes each), and two `0x7C` printer requests with 179 and 60 argument bytes. These are game-origin commands captured at the reader boundary, not injected substitute requests.

## Data integrity

| Card | Size | SHA-256 |
| --- | ---: | --- |
| Gameplay source: `card.bin.1` | 69 B | `29132131c3b78e6469619c7ee12e10cbfb6bd94a80892822ea37a3f5f7bac993` |
| Invalidated card: `card.bin.2` | 69 B | `a5196cfd0b01fb285b7ced3f6e4f681be61fccac3e0ef51a288580f561c83eee` |
| Restored card: `card.bin.6` | 69 B | `29132131c3b78e6469619c7ee12e10cbfb6bd94a80892822ea37a3f5f7bac993` |

The SHA-256 hashes were independently recalculated from the preserved research card files before recording this qualification. **No card payloads** are included in the repository; only hashes and metadata are retained.

The [payload-free original-command trace](cobra-jp-transfer-restore-live-2026-12-01-uart.log) preserves actual card-command and status transitions. The disposable research bundle also contains screenshots of the backup-present restoration prompt, backup-consumed state, and restored-card CHECK CARD DATA screen. These screenshot captures are *not* committed with the repository and were not used to infer hidden card bytes.

## Qualification scope and remaining work

- **Validated:** Cobra JP CBR1 service-menu transfer and restore operation with a gameplay-created card in an isolated PINE-only Linux research reader; separate saved-card output; exact track integrity; check/read/eject after restore.
- **Not yet validated:** the restored card being accepted in a **new normal-gameplay session**, long-term progress persistence over repeated sessions, or the stock Windows packaged `--reader-auto` hub-owner end-to-end path.
- **No newly required reader protocol patch:** the existing bundled `0x33` readback, `0x53` magnetic write, explicit virtual-card insertion and printer progression already handled the game's real command sequence. This commit documents qualification and its test evidence, not a new code-path implementation.
- **Other limits:** insertion remains an explicit operator event, not automatic guessing; guest IOP patch retirement on disconnect/reset remains unqualified; no physical printing, printer calibration, or PNG/JPEG reproduction was tested here.
- The persistent red **CARD R/W CARD EMPTY** text on some captures arose from a prior deliberate empty-card/dispenser fault injection in the reusable test profile. It did not prevent the later logged successful reader commands or normal `RPS 30 30 30` returns.

See [the original eight-function service-menu sweep](../../peripherals/reader/pine-reader-cobra-jp-card-menu-qualification.md) for the seven other function results and existing UART/readback/cleaning fixes.
