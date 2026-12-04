# Cobra JP CBR1 card service menu: live functional sweep

**Date:** 2026-12-01. **Target:** original Cobra The Arcade JP (CBR1 Ver. B), supplied stock unmodified PCSX2x6 v0.2.22 Linux, isolated disposable card directory. **Mechanism:** one PINE client with the independently checked three-word IOP transmit-budget patch and an isolated virtual C1231LR reader. No modified emulator executable, `.pnach`, fake guest-side commands, or guest UART TX cursor writes.

This is **live research-path qualification**, not a complete Windows packaged hub test or real-hardware qualification. The first service-menu sweep used synthetic disposable cards. A follow-up live JP run on 2026-12-01 used a genuine gameplay-created card to complete the transfer/restore sequence and verify the restored 69-byte track. See [the transfer/restore evidence report](../../games/cobra/cobra-jp-transfer-restore-live-2026-12-01.md) and its payload-free UART trace.

## All eight service-menu functions

| JP service menu function | Live outcome | Guest-origin activity / qualification detail |
| --- | --- | --- |
| 1. **CLEANING** | **Passed after explicit cleaning-card insertion** | Original `0xA0` began with `S=0x34` (WAITING_FOR_CARD) while the game displayed PLEASE INSERT CLEANING CARD. An explicit operator insertion event drove the card through read/write, thermal and eject positions. Returned to CLEANING START with `RPS 30 30 30`. The original unsupported-command reply `S=0x32` was a virtual reader bug. |
| 2. **READ/WRITE TEST** | **Passed** | Original `0xB0` dispense, `0x53` 69-byte magnetic write, `0x33` readback, and `0x80` eject. First research attempt gave CARD R/W VERIFY ERROR because the disposable reader lacked `0x33`; corrected with original **second-ENQ readback** and retested successfully. Saved a 69-byte new `card.bin` image, original bytes preserved. |
| 3. **CARD DISPENSER TEST** | **Passed** | Original `0xB0` twice and `0x80` once, no file written because no magnetic track was written. Menu returned normally. |
| 4. **PRINT TEST** | **Passed** | Original `0xB0` twice, `0x53` once, **two original `0x7C` print commands (210 and 41-byte packets)**, `0x80` eject. The game returned to PRINT START with normal `RPS 30 30 30`, and the virtual 69-byte card was saved. Printer used four-enquiry thermal-head status progression. No physical PNG or real printer was involved. |
| 5. **CHECK CARD DATA** | **Passed for restored card at reader/service-menu level** | Initially passed with synthetic track. Later, reinserting the actual restored gameplay-derived `card.bin.6` yielded original `0x33` with 69-byte readback and `0x80` eject, then returned to CHECK START at `RPS 30 30 30`. Recognition in a separate gameplay session is still untested. |
| 6. **TRANSFER CARD DATA** | **Passed with gameplay-created card** | Initial synthetic-card transfer did not yield a usable backup. With an authentic gameplay-created 69-byte card, the follow-up live run performed the original transfer/invalidation/print/eject workflow and the RESTORE menu subsequently displayed an available dated backup (`26/12/02 WED 00:47:49`, game clock). |
| 7. **RESTORE CARD DATA** | **Passed with valid player-card prerequisite** | With the gameplay-derived backup available, reinserting the invalidated card produced `0x33`/`0x80` only. Reinserting the original gameplay card triggered original `0x33` read, `0x53` 69-byte write, `0x78` print conditions, two `0x7C` print operations and `0x80` eject. The resulting 69-byte `card.bin.6` matched the source card's SHA-256 exactly; RESTORE subsequently showed `NO DATA` (backup consumed). |
| 8. **RESTORE CARD PRINT** | **Passed transport** | With `RPS 30 30 34` game requested a previously saved card. Explicit insertion led to original `0x33` read, **two `0x7C` print packets (196 and 68 bytes)** and `0x80` eject, then returned to RESTORE START and `RPS 30 30 30`. No generated PNG was checked. |

## Root causes and resulting code changes

1. **IOP transmitter:** JP CBR1 independently matches the three original EX MIPS words; raise 16-byte send limit to 255 through the authorized single PINE lease with strict original-code and VM-generation guards. JP no longer needs a modified host UART implementation.
2. **Readback:** `0x33` must report `S=0x33` before sending the 69-byte track on the next enquiry, once only. A missing-card read waits with `S=0x34` until an explicitly supplied card arrives; it must not be treated immediately as a read error.
3. **Cleaning:** `0xA0` is legitimate, not ILLEGAL_COMMAND. It waits with `S=0x34` until an explicitly supplied cleaning medium triggers transport and exit. Do not create a fake magnetic file for cleaning.
4. **Existing card insertion:** the shipping bundled reader now has a bounded `insert_existing_card('card.bin.2')` API, accepting only checked 69/138/207-byte saved cards in the current game/slot's card directory, and an optional explicit operator handoff marker. The original saved file is not overwritten by a read or eject.

## Operator insertion interface (experimental)

While the native service menu displays **PLEASE INSERT CARD**, place a UTF-8/ASCII filename such as `card.bin.2` in **`insert_card.request`** next to the saved cards for that specific game and slot. The reader consumes this local request at the next status enquiry only during an original `0x33` WAITING_FOR_CARD, validates the exact saved basename and track size, and loads the selected card. Arbitrary paths, unknown files, symlinks, and invalid track sizes are rejected. For **CLEANING**, create an empty **`cleaning_card.insert`** marker in the same card directory while `0xA0` waits with `S=0x34`.

These files are explicit **operator events**, not emulated Cobra UART packets, and are only a temporary control boundary until PiNE.LINK's GUI exposes insertion. The game still issues its own read, print and eject commands; the reader's magnetic data remains the source of truth. The same filenames work on all supported host platforms; ordinary PINE traffic and card persistence require no extra applications.

## Unresolved qualification boundaries

- **Transferred/restored gameplay card on Linux:** the original game completed both service-menu workflows and the restored 69-byte magnetic track matched its source byte-for-byte. Loading that card in a **separate normal gameplay session** and confirming retained player progress remains unqualified. A synthetic 69-byte card alone would not prove this behavior.
- The production `--reader-auto` hub path and Windows release have not been run through this complete JP menu sweep. The live test used a disposable research PINE owner with the same IOP code repair and virtual reader status behavior.
- Safe guest code restoration on disconnect / same-emulator-process VM reset remains limited: the guarded 3-word patch persists until guest IOP reload or VM restart, and a new process is required to rearm a reader lease. Do not claim removal.
- Card-print PNG generation is still separately handled by CTA-PRT-02; no JPG/PDF or calibrated physical printer output is claimed.

The initial sweep preserved its isolated synthetic card samples. The separate transfer/restore follow-up wrote new numbered cards only within a disposable game-specific research directory. **No card payloads, dongles, CHD media or proprietary game assets are included in the repository evidence.**
