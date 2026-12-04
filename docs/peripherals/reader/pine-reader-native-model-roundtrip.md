# PiNE.READER: native C++ model / real UART source card lifecycle qualification

Date: 2026-11-30. This is an **offline, isolated subsystem experiment**, **not a complete patched PCSX2x6 emulator run**.

## Source provenance and assembly

The user's nested Cobra research archive supplies:
- **PCSX2x6 v0.2.22 actual** `pcsx2/DEV9/ACUART.cpp` and `ACUART_GLUE.cpp`, with the opt-in PiNE LoCo `ACUART_LOCO.h` adapter applied to a disposable source tree.
- YACardEmu's **original upstream `Includes/CardIo.cpp` and `Includes/C1231BR.cpp`** (GPL-2.0-or-later).
- PiNE's Linux Unix-socket/PTY bridge.
- The original stock EX/JP Cobra initialization `02 07 10 00 00 00 31 03 25` and eject `02 06 80 00 00 00 03 85` frames.

The actual emulator UART translation units were linked into a standalone native harness with only unrelated emulator-wide host services stubbed. The **actual YACardEmu card state machine and disk I/O** were linked into a separate child process with only printer, logging and INI host services stubbed. Real AF_UNIX sockets and PTY reads/writes connected the processes. **YACardEmu's production `main.cpp`, HTTP host, and libserialport layer are not part of this test.** All cards were generated from deterministic synthetic bytes in private temporary directories. No game ISO, BIOS, CHD, security dongle or save was modified.

## Extended exchange: PASS

The native UART client sent Cobra's captured init and eject frames, status and enquiries to original YACardEmu C1231BR source and validated all frame BCCs:

| Stage | Response from original reader model |
| --- | --- |
| Init 0x10 | ACK `06`, then `02 06 10 A1 30 33 03 B7` |
| Eject 0x80 | ACK `06`, then **four** running frames `02 06 80 A0 30 33 03 26` |
| Eject completion | Fifth frame `02 06 80 A0 30 30 03 25` |
| Status 0x20 | ACK `06`, `02 06 20 A0 30 30 03 85` |
| Deliberately invalid XOR BCC | NAK `15` |
| Fresh correct status after the NAK | ACK and correct framed status, no stuck parser |
| UART IRQ | Generated via actual `ACUART::s_device->Tick()` **while RX data was pending** |

The first extended test incorrectly attempted to assert an IRQ after draining RX and returned code 11. That was a test timing error. We corrected the harness to invoke Tick while RX was pending and reran both revision-equivalent sequences successfully. The original C++ sources and LoCo bridge were not changed to satisfy the test.

## Full synthetic card cycle: PASS

Against the original YACardEmu C1231BR implementation:
1. Send `0xB0` to dispense a blank *virtual* card.
2. Send `0x53` with **three synthetic 69-byte tracks** (207 bytes total).
3. Send `0x33` to read all three tracks through the actual UART; receive all 207 matching bytes in valid length/XOR-framed packets.
4. Send Cobra's captured `0x80` eject command and poll until status reports completion.
5. Confirm the model wrote a `card.bin` of **exactly 207 bytes** equal byte-for-byte to the generated contents.
6. Stop the reader process and Unix/PTY bridge, create an entirely new process and bridge, reinsert the card through YACardEmu's original model, and re-read all 207 bytes.
7. Verify the card on disk remains unchanged after that restart and readback.

A sequential EX-labeled and JP-labeled run both passed. **They run the same test-generated commands** because the original EX and JP boots emitted the same init packet; they are *not* claims of actual JP/EX game-side read/write execution.

For the initial deterministic seed the saved card SHA-256 was:

`2e30becb2a2535339fdf0d5c571bcd3b4beca05f18a7b044af5485c6abe71cbd`

## Two-cabinet concurrency: PASS

Five rounds used two separate simultaneous native UART client processes, separate YACardEmu model processes, distinct LoCo sockets, isolated PTYs and private card directories. Each card carried a **different** synthetic data seed; therefore the files had different hashes and could expose accidental cross-cabinet mixing.

- **10 / 10** card issue/write/read/eject and restart/reinsert/re-read cycles passed.
- **20** fresh reader processes and corresponding separate serial transports started successfully.
- **0** incorrect byte comparisons; **0** wrong-length files; **0** mismatched card hashes across reload.
- Within every round the two cards' SHA-256 values were distinct, as intended.

Reproducibility: the source-only **PiNE-READER-native-card-qualification.zip** testbench includes original test harness sources, compilation scripts, minimal host stubs and a machine-readable 10-case summary. It requires the user-supplied patched PCSX2x6 sources, YACardEmu sources and the PiNE repository. It distributes none of those upstream binaries, game assets or card files. The archive's test runner was separately run successfully from a clean source-only reconstruction.

## BR versus LR and accurate card-insertion timing

Because Cobra's original 0x10 init and 0x80 eject packets are understood by **both** YACardEmu C1231BR and C1231LR, the early handshake by itself does **not** establish the original reader's model. An additional native source-level A/B test compiled unmodified `C1231LR.cpp` in the separate reader process alongside the previously tested BR implementation and transmitted the same captured Cobra requests through the same native PCSX2x6 UART path.

- **BR initial response:** `02 06 10 A1 30 33 03 B7`; no-card status uses position byte `A0`.
- **LR initial response:** `02 06 10 30 30 30 03 25`; no-card status uses position byte `30`.
- Both produced valid BCC-framed eject/status sequences and NAKed a deliberately bad checksum. This is **not** evidence of which position byte Cobra accepts.
- An initial LR "reload" fixture incorrectly marked a card inserted *before* reader initialization and reported WAITING_FOR_CARD. A second fixture inserted after init but while the BR reader remained at its ejected position, also produced no card data. These are sequencing problems in the **test fixture**, not proof of failed storage.
- The corrected fixture first completes a `0x20` status enquiry after initialization to clear the eject position, **then** signals a new synthetic card insertion into the reader model. With that ordering, **both BR and LR** reread all 207 persisted bytes after restarting the reader process. The saved file hash remained unchanged.
- The final five-round, two-cabinet stress suite was rerun with this more accurate **post-initialization insertion** sequence, and again passed 10/10 cycles (20 reader processes, no cross-cabinet card mixups).

**Product implication:** Card insertion must follow the reader's actual ready/no-card lifecycle, not merely the launcher starting the YACardEmu process. Model selection must be qualified by actual Cobra EX/JP serial response handling and the original READ/WRITE TEST result, rather than by assuming BR based on a single successful initialization command.

## Other regression tests

The repository's earlier **16** PiNE LoCo tests, **8** PiNE.READER controller tests and **5** Cobra service-log parsing tests were rerun successfully: **29 / 29** total. Expected command-line argument error messages from refusal tests are not test failures.

## Critical lifecycle safety issue: legacy HTTP `hasCard` is stale

An additional audit of **original upstream** `WebIo.cpp`, `CardIo.h`,
`C1231BR.cpp` and `C1231LR.cpp` uncovered an error in the earlier
PiNE.READER automatic shutdown assumption:

- The API's `GET /api/v1/hasCard` returns `CardIo::Settings::hasCard`
  verbatim. That field initializes to **false**.
- The BR model **never sets it**, although its actual reader state can move
  through the read/write head and eject positions.
- The LR model sets the field to **false** on eject but **does not set it
  true** when a card is inserted or moved under the read/write head.
- Thus even a genuine HTTP 200 with body `false` cannot certify a safe card
  ejection; a daemon that stops on that signal risks interrupting card I/O.

**Fix in PR39:** the default `ReaderController` no longer uses that upstream
HTTP flag to authorize unload. A disappearing game, revision switch or
SIGTERM/first Ctrl+C leaves the backend alive in `shutdown-blocked` until
a trustworthy independently validated device status probe is available;
an explicit second Ctrl+C can still force-stop with a warning. Synthetic
tests that inject a *known-good* probe continue to exercise the future
card-free grace period logic, but are not evidence that the upstream API
provides such proof. A new regression test ensures the unsafe default cannot
be reintroduced. All **30 / 30** current LoCo, reader-controller and
service-trace regressions pass.

A future production status API must report actual media occupancy, active
reader command state, and pending card writes/flush completion, rather than
relying on an unused legacy boolean.

## What remains unqualified

**This is not yet an in-game service test passing.** Stock full PCSX2x6 v0.2.22 EX produced **CARD R/W LINK ERROR**, as expected with no NM00021 UART handler. The full *patched* emulator executable could not be built from the supplied offline SDK because SDL3 and other development dependencies are missing. In addition, the isolated YACardEmu model process does not exercise the upstream app's web API, serial-port host code or printer.

Before allowing PiNE.READER to advertise READY or automatically attach by default:
- Build and cold-boot a full patched PCSX2x6 executable; verify original game-side RX, timing and **CARD READER-WRITER TEST -> READ/WRITE TEST** result for EX and JP.
- Test an actual complete YACardEmu executable on the serial backend, not just its unmodified C++ model.
- Qualify native game-issued 0x53/0x33 payloads, card format, service output, save/eject and cold-restart persistence with disposable media.
- Qualify Windows named-pipe behavior, fault containment and at least two real simultaneous Cobra game cabinets.
- Keep PR39 draft until live game-side bidirectional communication and the service-menu result are verified.

Related: [service-menu stock negative control](../../games/cobra/cobra-service-reader-qualification.md), [LoCo transport audit](../loco/loco-transport-audit.md), [reader architecture](pine-reader.md).
