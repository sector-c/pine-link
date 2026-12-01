# Cobra EX physical card insertion: live research (2026-12-01)

**Status:** Real-emulator physical insertion and blank-card read rejection demonstrated. Original gameplay registration and returning-player YES/NO branches are not yet qualified.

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
