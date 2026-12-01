# Cobra EX physical card insertion: live research (2026-12-01)

**Status (updated 2026-12-01):** Original Cobra EX gameplay new-card purchase, magnetic write, original print/eject, saved player file, and the empty-inventory YES/no-insertion timeout were demonstrated live on a disposable stock Linux emulator. These follow-up results supersede the earlier incomplete gameplay qualification below. Windows, JP and later saved-card reinsertion remain unqualified.

## Setup
Stock supplied PCSX2x6 v0.2.22 Linux AppImage, Cobra EX CBR2 Ver. B, disposable original-game config/SRAM, separate card inventory and live PiNE.LINK reader bridge. The original game and emulator binaries were not patched. Private UART contents are excluded from the trace.

## Root cause in the model
The reader initializes with R=30 (no card), but the previous model automatically moved the selected or blank card into the read/write head whenever an original 0x33 read waited. This conflated *selected virtual card* with *physically inserted card*. The YACardEmu reference uses a distinct insertedCard event followed by ejection/grab behavior.

The revised model keeps the persistent per-slot selection but only inserts a returning-player card when an explicit per-slot insertion request is queued. The game must already be performing an original 0x33 read. Card selection does not insert. Original 0x80 ejects and allows optional removal at R=34; a subsequent read starts from R=30. Original 0xB0 dispensing new physical card stock remains independent from a player's insertion.

## Live test A: no physical insertion
Cold booted Test Mode ON, CHECK CARD DATA, CHECK START, empty inventory and no insertion request. Original game sent 0x33. Owner trace gave R/P/S 30 30 33 followed by 30 30 34; the screen displayed PLEASE INSERT CARD and stayed there. No card was automatically promoted to head position.

The bridge subsequently failed closed with “unrecognized EE reader queue layout or cursor” before the operator inserted a card. A later read-only PINE inspection showed the queue back at its expected (4,4,0xCEDA80). This is an independent transient bridge guard issue; delayed insertion was not qualified in that attempt.

## Live test B: explicit blank insertion
Cold booted a second time with the blank insertion request prequeued. CHECK CARD DATA caused the real 0x33 read, after which the model consumed the pending physical insertion event. Genuine guest-delivered status transitions:

- 31 30 33: card at magnetic head, read still running
- 31 31 33: unreadable magnetic track, operation still running
- 31 31 30: read completed

The original Cobra screen changed from PLEASE INSERT CARD to CARD R/W READ ERROR / PLEASE TURN OFF TEST SW. No registered card.bin.N player file was fabricated. This is an expected read error on explicitly inserted unrecorded blank stock.

## Normal gameplay
A third cold boot with Test Mode OFF accepted original JVS coin, mode and character selection, and advanced to normal gun gameplay with reader handshake verified. Those initial gameplay steps did not issue 0x33, 0xB0 or 0x53, and no virtual card was auto-inserted. The late game Psychogun Card ownership, buy-new-card and no-card branches have not been fully exercised, so the gameplay E51 bug is not yet declared resolved.

## Tests and limits
Local bundled Python regression matrix: 210 tests passed after the revised model and repairing two malformed preexisting test files. Coverage includes selection versus insertion, blank and saved-card reads, original 0xB0 / 0x53 / 0x80 operations, shared-card locking, cleaning and printer behavior, optional removal and per-slot defaults.

Still needed: a real gameplay YES and NO path, actual player card creation and reinsertion across cycles, removal during genuine ejection, JP and Windows live tests of the exact combined mainline build, and independent investigation of the EE cursor fault. The experimental service-menu result is not proof of complete normal gameplay support.

## Additional normal-game cabinet-input probe

A further independent cold boot with Test Mode OFF, no coin and original Start input mapped to Return did not produce a card ownership prompt; the game continued its attract cinematic. Adding one coin (displayed 1/1 credits), pressing Start, then foot pedal/trigger produced an extended black game display while PCSX2 remained responsive and the reader owner remained attached. The privacy-safe UART trace still recorded only the startup 0x10 initialization, with no 0x33 read, 0xB0 dispense, 0x53 write or 0x80 eject. This does not identify the black display as a reader error, and **does not** qualify or reproduce the ownership/purchase prompt. It should not be taken as evidence that the physical insertion fix resolves the gameplay E51 warning.


## Follow-up: paid new-player card created and ejected (2026-12-01)

Operator GAME OPTIONS had **CARD R/W: NONE** during earlier attempts, disabling the card purchase branch despite successful 0x10 reader handshakes. Set CARD R/W to ON and verified persistence across cold boot. COIN OPTIONS listed a new-card price of two coins.

In fresh gameplay, the player inserted a coin and pressed the pedal. Cobra presented "Do you have a Psychogun Card?", then the player chose NO. After paying two additional coins, the game explicitly confirmed the new card purchase and stated that it would eject the card at the end of play. Registration proceeded through player-name entry and confirmation, then a normal paid play session. The exact traced original commands included two 0xB0 card dispense operations, two 0x53 magnetic writes (80-byte command frames, 69-byte track data each), and two 0x7C printer operations.

At game-over, the CONTINUE? countdown expired with no extra coin. Cobra then issued its original 0x80 eject command, and the guest-visible reader R/P/S sequence was:

- 31 30 33: internal card at magnetic head, eject running
- 34 30 33: card reached eject position
- 30 30 33: card removed from slot, eject running
- 30 30 30: eject operation completed

The reader created a real **69-byte** `card.bin.1` and `selected_card.current` recorded cabinet 1's new default. The card file SHA-256 in this disposable fixture was `b14f15dedadcaae6dbd17dddf3622c2392bf99ff0d643e6d3c9c4a62d79bb855`. The card contents are not included in the report. Cobra returned to attract mode. This is a qualified original-game purchase/write/print-command/eject/persist cycle for **Linux Cobra EX**. PNG creation wasn't part of this test because print capture wasn't enabled; registered-card re-insertion also remains a separate test.

## Follow-up: player selects YES with no saved cards

To test the mistaken YES path independently, the emulator was cold-booted again with CARD R/W still ON but a **new, empty** PiNE.READER card library. The only file initially created was the zero-byte `card.bin` blank-stock template. After one credit and the pedal, the game displayed "Do you have a Psychogun Card?" with YES selected.

Without issuing any `--card-insert` action, the game sent original 0x33 and received R/P/S `30 30 33`, then `30 30 34` (waiting). No registered card was available and PiNE.LINK did not fabricate or physically insert one.

On expiry of the ownership/insertion countdown, **Cobra itself offered "Would you like to purchase a Psychogun Card?"**, with a two-coin purchase option and NO. On expiry of that second purchase prompt, the game advanced to character selection (play without purchasing). The original guest later sent 0x80; no 0xB0/0x53 occurred in this empty-library test and the card inventory still contained only the zero-byte `card.bin` template. No gameplay E51 occurred along this specific timeout path.

**Outstanding:** Verify a saved, registered card being explicitly inserted, read and updated through the complete returning-player YES branch in normal gameplay; test a second live save/eject cycle; repeat the combined implementation on Windows and Cobra JP. No changes to reader protocol were needed for either of these follow-up behaviors.
