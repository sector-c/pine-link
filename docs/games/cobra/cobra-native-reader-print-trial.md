# Cobra native socket trial with two readers and printers

2026-12-06. The experimental TEST_COBRA_NATIVE.cmd now enables both
independent C1231LR reader/writer models and PiNE.PRINT capture by default.
No production hub changes and no extra PINE connection. The new runtime
shares each owned cabinet's existing pinned PINE object with the existing
UART OwnerBridge, using the trial's owned-process check rather than the
external Windows reader admission policy. The relay thread serializes
both UART steps with native socket RPC dispatch. Reader models start while
both guests are verified installed and paused, then the original UART
handshake and printer font upload run after resume. Reader failure or
a lost lease retires the trial. Disconnect model sockets before closing
PINE, allowing acknowledged card data and printer jobs to flush; do not
kill a connected model on an uncertain commit.

## Windows usage

    git fetch origin
    git switch research/cobra-native-socket
    git pull --ff-only
    beta-tests\TEST_COBRA_NATIVE.cmd

For the in-place beta candidate, see [launch and recovery notes](cobra-native-in-place-review.md). The same reader inventory and printing behavior apply.

Choose the correct revision and two correctly prepared independent PCB
profiles, as in the native-runtime-trial report. Close other emulators,
Start.cmd and other reader/PINE clients first. The normal portable
reader/games/cobra.ex/cards or reader/games/cobra.jp/cards inventory is
used, with independent slot-1 and slot-2 selection controls. This means
real saved cards selected during the experiment can be updated; back up
the inventory before testing. Print JSON and PNG are saved next to each
numbered card. Existing font priority and card artwork selection apply.
The launcher logs the path and the exact separate card-selector command.

For EX, in a separate command window in the same repository:

    python -m hub.card_gui --revision ex --slots 1 2

For JP substitute --revision jp. The usual physical insert/take-card
controls and native saved-card shoot-to-insert path are enabled. Select
blank/new player or an existing card for each cabinet. A blank card
requires the actual game workflow, not a fabricated magnetic record.
Explicit launcher arguments can select a separate --reader-state-dir,
--reader-card SLOT:card.bin.N (or SLOT:blank), and --reader-font-source.
Use the same state directory for the card selector. The --no-readers
option is a socket-only diagnostic and is not the combined test.

## Evidence and limitations

Original EX and JP, stock Linux PCSX2x6 v0.2.22, independent private
profiles and disposable card libraries. Each trial ran 60 seconds after
resume. Both native sockets opened, both original reader init handshakes
completed, and each reader received 32 native font-upload commands.
EX: 2573 sends, 2571 receives, two pre-open drops; JP: 2541 sends,
2540 receives, one pre-open drop. Final modes 3/3, good counts 32/32.
Both reader models and emulators exited normally. No guest-driven
magnetic read/write or print/eject transaction was observed in these
boot trials. The original UART bridge in the supplied snapshot differs
from current branch only by an independent CLI timer call. Both final
local source changes (console process-group isolation and requiring
handshakes at trial end) were tested offline, not rerun live.

The four new integration tests cover owned lease validation, duplicate
PINE-client rejection, actual authenticated model subprocesses with
synthetic native-format card/print commands for each revision, and
reader failure/deadline detection. The subprocess tests create two
independent magnetic records and paired print JSON/PNG per revision;
they exercise model transport, not a game-driven read/write.
72 focused tests passed (plus 25 subtests), including the new integration,
Windows copy preparation, reader, magnetic writer, print capture,
shared-card locking, physical lifecycle, JP protocol and picker tests.
The local original renderer, layout and owner-bridge source were
reconstructed from current branch patches and hashes verified for the
final focused run. A full current-branch regression was not performed;
direct GitHub clone unavailable and older snapshot used for other
dependencies. No actual Windows execution, native full-game card
issuance or print, phase-89 transition or rejoin qualification yet.
Normal main and TC4 remain unchanged.
