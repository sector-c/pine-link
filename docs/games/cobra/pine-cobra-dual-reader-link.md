# Cobra multiplayer + two readers: shared PINE cohort (experimental, Linux)

**Status:** code-level integration candidate; a live two-emulator paired session
with concurrent reader traffic has **not** yet been qualified. This opt-in
path preserves the existing stand-alone Cobra relay and stand-alone reader
qualification as separate defaults. It is not a production claim.

## Goal and architecture

Each cabinet has its **own** local original C1231LR UART, independently
instantiated reader model and separate slot control state. Bundled readers
share one protected magnetic player-card library per Cobra revision. There is
no new reader-to-reader network protocol; the reader models only share local
filesystem state, never UART payloads or PINE connections.

The original link relay is responsible only for the two-cabinet game traffic.
Both functions use the **same PINE connection per cabinet**:

```text
PiNE.LINK HubManager
  |-- PINE slot 1 [one pinned request/response socket]
  |      |-- original Cobra PCB1 i.LINK relay endpoints
  |      `-- original Cobra PCB1 UART <-> private C1231LR reader 1
  |
  `-- PINE slot 2 [one pinned request/response socket]
         |-- original Cobra PCB2 i.LINK relay endpoints
         `-- original Cobra PCB2 UART <-> private C1231LR reader 2

Per-game shared storage:
  reader/games/cobra.jp/cards/card.bin.1
  reader/games/cobra.jp/cards/card.bin.2
Per-socket selection/request state:
  reader/games/cobra.jp/slots/slot-1/selected_card.current
  reader/games/cobra.jp/slots/slot-2/selected_card.current
```

`pine_sol.Pine.call()` serializes each request/response transaction under a
per-client thread lock, so two workers do **not** interleave PINE reply bytes
on one socket. This does **not** guarantee bounded emulator-frame latency or
game-level atomicity across the UART and link subsystems.

## Opt-in Linux CLI

Configure two **distinct independently booted** supported Cobra EX
or Cobra JP PCSX2x6 endpoints. Choose either the native absolute Unix PINE
socket paths, or the supported hub endpoint configuration.

```bash
python pine_link.py --reader-auto --cobra-auto \
  --slots /absolute/pcsx2-cabinet-1.sock /absolute/pcsx2-cabinet-2.sock \
  --reader-capture-prints \
  --reader-card 1:card.bin.1 --reader-card 2:card.bin.2
```

For a new player, use `--reader-card 1:blank` or omit the flag and explicitly
insert a card. Player cards are stored in a **shared per-revision library**;
each slot retains an independent selected card. A process-held lock prevents
concurrent insertion or rewriting of the same player card. CLI selections
remain per PiNE.LINK slot. The separate
`--reader-cards-ui` selector can change each reader's next card while the
cohort is running. The UI's pending state is not an acknowledgment from the
original game.

**Prerequisites:** Two original, correctly fingerprinted **matching**
Cobra revisions; genuine PCB1/PCB2 role evidence; running original VMs; two
verified distinct PCSX2 process generations; explicitly enabled reader
permissions from the trusted protocol registry; Linux Unix PINE discovery
with process evidence; and a cold game start early enough for both original
reader initializations. No guest binaries, ISO modifications, external
YACardEmu installation, emulated second reader connection, or `.pnach`
is introduced here.

## Reader-first admission sequence

1. The original hub discovers and fingerprints both independently booted
   Cobra instances. `ReaderAuto` starts one **private bundled reader model**
   per slot and takes one restricted pinned hub reader lease per instance.
2. Each reader performs the original UART initialization; the hub accepts
   `OWNER_READER_HANDSHAKE verified <revision>` rather than treating
   merely opening a socket as authenticated card hardware.
3. `CobraReaderPairAdmission` waits for **exactly two matching** healthy
   reader leases. It revalidates both session tokens, configured permissions,
   backend eligibility, process identities, physical connection epochs and
   game revision. Unknown/mixed/third-cabinet cases are refused.
4. The verified `DirectCobraDriver.bind()` checks each original game
   identity and PCB role against the **already pinned** reader clients.
   This is read-only; no link initialization is performed during binding.
5. `HubManager.start_cobra_reader_pair_session()` atomically transfers
   both reader session IDs to one cohort SID. The PINE objects are neither
   unpinned nor reconnected. `ReaderAuto` relinquishes ownership of the
   two model processes only after successful transfer.
6. The cohort drives the original two-console relay on a worker while the
   original two reader workers continue their independent UART loops. The
   PINE socket itself remains the hub's connection. No new hub port is
   opened or reader-to-reader messages forwarded.
7. On an expired process generation, interrupted relay, reader failure,
   permission revocation, or shutdown, the cohort first stops and joins
   the link worker, then stops both UART workers, waits for card model
   spool closure, and *only then* permits the hub to close/unpin both
   PINE connections. Cleanup uncertainty quarantines both endpoints;
   the same emulator process is not silently rearmed.

## Safety and qualification boundaries

- **Linux only.** Windows still rejects the combined mode until full Windows
  process and UART timing qualification; independent Windows reader operation
  is unaffected.
- **No forced reconnection.** A new native session requires fresh original
  guest process generations, just as before. Do not reset or load savestates
  while a combined session is active.
- **Reader payload isolation.** No magnetic card tracks are transported to
  the other cabinet via UART or logged by the hub. Both cabinets use one
  per-revision card and optional JSON print library, with independent reader
  selection state and exclusive per-card insertion locks.
- **No guest patch restoration claim.** The qualified original-code TX budget
  patch remains guarded by the preexisting reader owner. In-process guest
  reset, interrupted teardown and original link-phase behavior remain
  separate live qualification gates.
- **PINE serialization is not scheduling proof.** A printer font upload or
  card commit may temporarily delay the link relay. A real paired session,
  dual simultaneous card writes, printer activity during live gameplay,
  and original two-player finish/scorecard persistence must be measured
  before removing the experimental label.

## Regression evidence

`tests/test_cobra_reader_pair.py` exercises two checked reader leases,
single-connection transfer, original two-peer admission, safe cleanup,
permission revocation, denied incomplete handshake and stale tokens with
synthetic Linux peers. It does not claim physical printer fidelity or a
live original-game test.

The tests for the existing reader-only and link-only paths remain part of
the CI matrix. Both launch modes retain their original independent options.
