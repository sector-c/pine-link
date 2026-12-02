# PiNE.READER automatic activation, experimental opt-in

The normal PiNE.LINK discovery hub now supervises explicitly permitted Cobra EX/JP reader processes
**only** with explicit `--reader-auto`. It does not enable a reader for every
arcade game or modify any PCSX2 executable. The default hub behavior remains
unchanged. Linux-only, reader-first Cobra multiplayer is available as an
**experimental** simultaneous `--reader-auto --cobra-auto` opt-in after both
cabinet readers authenticate; original paired gameplay still needs testing.

**Diagnostic for gameplay E51 / CARD R/W LINK ERROR:** Start
`TEST_COBRA_READER.cmd` from the PiNE.LINK root (or pass
`--reader-trace-cards` with `--reader-auto`). The console prints bounded,
privacy-safe `OWNER_CARD_CMD` (original command ID and frame length) and
`OWNER_CARD_RPS` (reply command, R/P/S status transitions). Neither trace
shows magnetic card bytes, print contents or player information. If Cobra
shows **"Do you have a Psychogun Card?"** and you have never registered one,
choose **NO** to follow the new-player issuance path. **YES** exercises a
returning-player `0x33` read, so a blank card is expected to produce a
magnetic read error, not a valid player registration. The earlier boot-time
CARD R/W LINK ERROR is a distinct problem and is not explained by that choice.

## Physical card lifecycle (new, experimental)

**Selected player is not physically inserted.** On boot, during an idle game,
and following a completed eject, the reader reports `R=30`. The persistent
`selected_card.current` only identifies which player can be inserted next.

Cobra's original `0x33` enters RUNNING (`30 30 33`) and then WAITING
(`30 30 34`). **In the default reader mode, press JVS P1 Start only after
WAITING appears.** PiNE.LINK observes a new press in the original game's
EX/JP guest input state through its existing authenticated PINE lease. This
queues insertion of the saved selected card. A held Start from before WAITING,
a missing/unselected/blank card, and unreadable or inconsistent guest input
never cause insertion. Explicit operator controls remain available:

```bat
Start.cmd --card-insert 1 --revision ex
Start.cmd --card-insert 2:card.bin.3 --revision ex
Start.cmd --card-insert 1:blank --revision jp
```

`--card-insert 1` uses the slot's saved default; with a truly empty shared
library it inserts unrecorded blank stock. `--card-swap 2:card.bin.3` only
changes the chosen player and never simulates physical insertion. There is no
requirement to register a player card before the device can detect insertion.
Inserting a completely blank card into a *returning-player* read produces
CARD R/W READ ERROR, not a legitimate player identity.

On the original `0x80` eject, the card visits the eject position (`R=34`)
and the existing reader returns to no-card (`R=30`). To explicitly simulate
the human taking the ejected card at that position, use:

```bat
Start.cmd --card-remove 1 --revision ex
```

That optional request applies only after the game's eject and cannot grab
a card from inside the mechanism or force a guest UART command. A legitimate
new-card purchase/dispense is different: the original game's `0xB0`
dispenses fresh blank stock internally, followed by its own `0x53` write,
`0x80` eject, and automatic per-slot default selection of the new player.

**Live EX qualification (2026-12-01):** A cold-booted stock PCSX2x6 service
CHECK CARD DATA sent `0x33`. With empty inventory and no insertion request,
Cobra stayed at PLEASE INSERT CARD, `30 30 34`. On a separate cold boot
with the physical blank insertion queued, Cobra received `31 30 33`,
`31 31 33`, `31 31 30` and displayed CARD R/W READ ERROR as expected.
This is a test of card detection and read error, **not** yet a successful
normal gameplay new-card purchase or registered-card re-read on Windows.
On the first boot, the bridge later rejected a transient EE queue layout
before an insertion attempt; that independently deserves investigation.

## Purchase-to-next-game console diagnostics

The bundled reader now emits **sanitized card lifecycle events to the normal
PiNE.LINK console**, not just the UART handshake. A successful new-card
purchase and eject should produce events like these, for the correct cabinet
slot (filenames/numbers are examples):

```text
READER CARD CREATED slot=1 file=.../reader/games/cobra.ex/cards/card.bin.1
READER CARD SELECTED slot=1 card=card.bin.1
READER CARD EJECTED slot=1 card=card.bin.1
READER CARD REMOVED slot=1 card=card.bin.1
```

The *selected* file is now the cabinet's default, but it is **not inserted**
during boot or idle gameplay. On the next game, choose YES when Cobra asks whether you have a card.
When the reader shows WAITING, press **JVS P1 Start** (not JVS Enter, gun
trigger or foot pedal). The console should show:

```text
READER CARD WAITING slot=1 selected=card.bin.1; press JVS P1 Start to insert
READER JVS START INSERT REQUESTED profile=cobra.ex
READER CARD INSERTED slot=1 card=card.bin.1
```

This is a read-only observation of EX/JP's original, byte-swapped JVS P1
switch state. It does not change the game's JVS behavior or the original
reader ACKs. A locked card's insertion request remains queued until it is
available, subject to the existing card lock. Manual operator insertion
takes priority, and `--card-swap` changes only the selected next card.
The original `0x80` eject automatically returns the reader to empty.

To restore automatic insertion immediately after WAITING for a saved card,
launch the hub with `--reader-insert-mode automatic`; that is an optional
compatibility fallback, **not** the default. Start-mode PINE observation
requires the bundled Python reader. An unreadable or inconsistent EE switch
word fails closed to WAITING rather than guessing a press.

If the console never prints **CREATED** when the game ejects a purchased card,
look for a missing or failed original `0x53` write and `0x80` eject instead
of assuming that a successful printer pass means a player file was saved.
If CREATED/SELECTED appear but INSERTED does not, check the real `0x33`
WAITING reply, selected card file validity, any queued manual insertion and
the other-cabinet card lock. Events contain
filenames and actions only, never magnetic contents or printable card data.
The event channel never changes game ACKs, and logging failures do not block
card persistence. With an explicitly configured external
`--reader-exe`, these built-in model events are not available.

## Numbered player cards and operator selection

The built-in virtual reader treats `card.bin` as a **reserved, zero-byte
blank-card marker**, not a fabricated magnetic track. New gameplay-created
cards start at `card.bin.1`, then `card.bin.2`, etc. Each EX/JP game
revision has one shared inventory across all cabinets. Every cabinet keeps
its own persistent selected card. On a fresh setup the first newly issued
registered card becomes the default for that cabinet; later registration
never silently switches away from the current default.

**One preselected player per cabinet (CLI):** For example, on Windows:

```powershell
python pine_link.py --reader-auto --confirm-disposable --slots 28011 28012 --reader-card 1:card.bin.4 --reader-card 2:card.bin.1
```

Use `--reader-card 1:blank` to begin with an unregistered card in cabinet
1. On Linux, use absolute Unix PINE sockets in `--slots` and omit the
Windows disposable flag. Card selectors require the included Python
reader, not `--reader-exe`. Without an explicit flag, the reader restores
the cabinet's last accepted selection; on a fresh cabinet the first created
player card becomes its default. Numbered cards specified at startup must
already exist as complete files in the shared library.

**One-shot live card swap:** From another terminal, while the normal hub is
running, queue a different player card without opening another PINE client:

```bat
Start.cmd --card-swap 2:card.bin.3 --revision ex
```

Use `--revision jp` for Cobra JP or omit `2:` for slot 1. The command
validates a numbered card in the shared library and places a safe
`select_card.request` marker for the chosen slot. It returns immediately;
actual selection occurs when the reader next reaches a safe original enquiry.
The equivalent startup option remains `--reader-card 2:card.bin.3` alongside
`--reader-auto`.

**Optional desktop picker:**

```powershell
python pine_link.py --reader-cards-ui --revision jp --slots 1 2
```

This opens independent previous/next selectors for the cabinets. Each
player card can have a 1–32-character **nickname** stored in
`card_labels.json`; card contents are never altered to change a label.
The picker writes a tiny atomic `select_card.request` marker within the
private `games/<game>/slots/slot-N/` directory. The reader consumes it only at a safe original
status enquiry. A queued selection is not proof of insertion; it can be
held until the current read/write/print/eject finishes. A selected numbered
card is automatically inserted **only after Cobra sends a real `0x33`**;
no synthetic game command is created.

**Managed save behavior:** With a selected card (startup, persisted default
or picker), rewrites to that player card update the same numbered
`.bin` atomically, preserving the previous 69/138/207-byte contents in
`card.bin.N.bak`. New dispensed cards always get the next free number;
`blank` selection follows the newly issued card. Without a managed
selection, manual `insert_card.request` preserves the
research service-menu behavior: a rewritten source card is saved as a new
numbered snapshot rather than overwriting the source. This protects the
previously qualified JP transfer/restore research sequence until the
new managed-mode service flow can be retested end-to-end.

**Limitations:** The named selection is per configured PiNE.LINK slot,
not a physical PCB identity inferred from guest RAM. A process-held,
cross-platform file lock protects each inserted numbered card from concurrent
insertion or overwrite by another reader. Normally it is released on eject
or reader-process exit; if PiNE.Print has a queued JSON/PNG update, the lock
remains held until that background write completes. Selecting a busy card
remains pending rather than
silently overwriting another cabinet's progress. The GUI is a
separate optional Tkinter window, not yet the integrated hub status GUI.
Card/print content decoding to infer player names is not implemented;
nicknames are user-assigned. Linux supports a **separate experimental combination** of `--reader-auto`
and `--cobra-auto` after both independent readers authenticate. See the
[dual-reader shared-PINE cohort design](pine-cobra-dual-reader-link.md).
Live simultaneous native pair play, two completed gameplay card updates and
Windows joint admission are not yet qualified.

## Prerequisites

- Linux, stock PCSX2x6 v0.2.22 and a local Unix PINE socket.
- Windows 10+ and a stock PCSX2x6 local PINE TCP port. Python `AF_UNIX`
  is not required; the included reader uses authenticated localhost TCP.
- **Python 3.10+ and the PiNE.LINK source checkout are sufficient.** The
  included `adapters.reader.c1231lr` module implements the qualified card
  commands using the Python standard library; no compiler, YACardEmu source
  tree, extra package installation or native reader executable is required.
- Disposable Cobra EX or Cobra JP (CBR1) with their original verified guest code.
  Both were tested with stock PCSX2x6 on Linux. The Windows implementation
  has simulated lifecycle tests but not native Windows emulator card-test qualification.
- The emulator and its game assets remain separately configured. This command
  does not install patches, configure controls or manage BIOS/SRAM.

```sh
python pine_link.py --reader-auto --slots /absolute/path/to/pcsx2.sock
```

The `--slot` / `--slots` options remain the sole source of PINE endpoints,
including when connections disappear. `--reader-cooldown 3` is the default.

By default, reader storage is **portable**, beside `pine_link.py` or the
packaged PiNE.LINK executable:

- Cobra EX shared cards: `reader/games/cobra.ex/cards/`
- Cobra JP shared cards: `reader/games/cobra.jp/cards/`
- EX cabinet 1 state: `reader/games/cobra.ex/slots/slot-1/`
- EX cabinet 2 state: `reader/games/cobra.ex/slots/slot-2/`

Magnetic tracks, PNG artwork, print JSON, labels and SVG pools belong to the
shared per-revision library. `selected_card.current`,
`select_card.request`, `insert_card.request` and cleaning requests are
per-slot files. The default does **not** use AppData. `--reader-state-dir PATH`
changes the root on either OS. This pre-release layout does not migrate
previous per-slot directories or combine EX/JP player cards.

Reader packet logging goes to `/dev/null` by default to avoid leaking
card bytes; the bridge's internal temporary log records lifecycle events only.

### Windows experimental command

No Visual Studio installation or separately prepared YACardEmu source is required.
Open normal PowerShell in the extracted PiNE.LINK directory. Start PCSX2x6 with **PINE enabled on TCP 28011** (or the port you choose),
then launch PiNE.LINK before Cobra cold-boots:

```powershell
python pine_link.py --reader-auto --confirm-disposable --slots 28011
```

On Windows, the bridge uses the same original IOP UART verification and
frame parser, but the PINE connection is 127.0.0.1 TCP, and a separate WinSock
authenticated ephemeral `127.0.0.1` TCP socket connects the included Python reader model. Each session has a private port file and a random 256-bit secret.
Both reader and bridge
processes are supervised. The bridge is bound to the observed Win32 PCSX2 PID
**and creation FILETIME** (peer ownership observed through the local TCP table),
not to SRAM contents. If identity cannot be corroborated, activation is refused.
The Windows detach command uses a private `detach.request` file and waits for
cooperative bridge exit. It never calls Windows `TerminateProcess` on the
PINE-writing bridge. PCSX2 is never relaunched by PiNE.LINK; the original
port configuration stays active across discovery cycles.

Windows native card read/write and emulator-reset races
**still require a real Windows PCSX2x6 test** before calling Windows production
support. Windows still requires a native JP card-cycle qualification.

## Admission policy

The hub must select the **built-in Cobra EX or JP executable fingerprint**, plus an explicit reader-enabled `.protocol` declaration for that exact digest. The node
must be running, unleased, backed by a verified process identity (Linux
process start time or Windows PID plus creation FILETIME), and reachable
via the appropriate local PINE transport. Two other conditions are required:

- The original IOP UART globals, opcode fingerprint, and original RX zero
  cursors must match the compiled owner bridge. Too-late attachment fails
  closed. The actual original `0x10` / C1231LR response establishes readiness.
- Every new hub-owned reader attempt must use a new verified emulator process
  after a stopped session. A new PINE connection or hub discovery generation is
  not evidence of a fresh VM. A three-second cooldown alone never authorizes
  reusing stale UART data.

The supervisor owns both subprocesses and shuts down the PINE-writing bridge
**before** its model. If the bridge will not cooperatively exit, that endpoint
is quarantined and no second writer is launched. On a normal VM shutdown,
reader buffers are discarded, prior cards remain on disk, and discovery keeps
scanning the same configured endpoints. Pausing suspends reader UART traffic.

Console events: `READER STARTING`, `READER BRIDGE STARTED`, `READER CONNECTED`,
`READER DETACHED`, `READER START FAILED`, `READER BRIDGE ERROR`,
`READER RESTART REQUIRED`, and `READER QUARANTINED`. The hub emits
`SESSION_FAULTED` with the original worker exception, bridge phase and latest
command IDs. Neither raw card payloads nor personal card contents are emitted.

## Known limitations

- A fingerprint can become readable **after** Cobra has already transmitted
  initialization. The bridge then rejects late attachment; reboot the guest
  cleanly after starting PiNE.LINK. A separate early-bootstrap capability is
  needed to eliminate this boot-time race.
- Some VM resets do not report a stable shutdown status or preserve stale
  SRAM. The hub does not clear SRAM and does not infer a new guest solely from
  retained RAM. An unannounced GUI Reset can race active PINE writes and crash
  the emulator. This reactive observer does **not** provide a safe reset fence.
- Native Windows/TCP card operations are not yet live-qualified. Physical
  reader timing and **Linux combined Cobra multiplayer live** qualification remain pending.
  Windows continues to reject the combined mode.
- This feature is an experimental adapter, not general user-card support.

The automatic discovery hub itself need not restart: its leased reader worker
and isolated card-model subprocess come and go. Stop the reader before shutting
 down the VM. Fully exit PCSX2 and cold-start a new emulator process before
 rearming the reader; same-process VM resets are not qualified.

## Protocol-defined reader permission

PiNE.LINK's normal protocol selection supplies the writer permission. A
schema-v5 System 2x6 protocol includes a strict `peripherals.reader` object:

```json
"peripherals": {
  "reader": {
    "enabled": true,
    "adapter": "sanwa_c1231lr",
    "guest_memory_writes": true
  }
}
```

Both `protocols/cobra.ex.reader.protocol` and
`protocols/cobra.jp.reader.protocol` declare this permission with *different*
original executable digests. The declaration **cannot** grant writes by
itself: the built-in, non-extensible adapter catalogue independently permits
only those two digests and binds them to a revision-aware writer. The bridge
re-verifies the running executable before accepting any memory writes, and
checks original IOP UART code, runtime capacity, and an empty RX ring.

JP's nine EE card-write MIPS anchors were observed directly on its CBR1 game
code, not copied from EX; they use a different verified staging frame location.
If the runtime code, ring layout, write bytes, checksum or game identity differs,
JP fails closed rather than applying the EX fallback.

### Linux Cobra JP live qualification (2026-11-30)

A disposable stock PCSX2x6 v0.2.22 JP CBR1 session independently identified
`cobra.jp`, accepted original C1231LR handshake and reached `RPS: 30 30 30 /
TEST START`. Two successive service-menu cycles sent genuine `0xB0` dispense,
80-byte `0x53` writes, a 77-byte `0x33` readback and `0x80` eject. Both returned
to `TEST START` without a visible error. The reader saved two separate 69-byte
cards, each byte-matching its own observed write/readback. This qualifies the
specific Linux guest configuration, not physical motor timing, Windows JP,
unknown revisions or surprise attached Reset.

Live JP qualification report: [Cobra JP CBR1 card cycles](pine-reader-cobra-jp-live-qualification.md).

## Optional external reader for research

`--reader-exe /path/to/reader_socket_cobra_lifecycle` remains available as
an explicit developer override for comparing the built-in model with earlier
C1231LR research. The legacy C++ wrapper and build scripts are retained only
for that purpose. Their separately licensed source dependencies are **not**
needed by ordinary PiNE.LINK users, nor are they shipped in the Python reader.

The built-in implementation covers Cobra card initialization, status,
new-card dispense, 69-byte track write/readback and eject sequences qualified
on Linux. Printer functionality and user-inserted physical cards are outside
its scope. Native Windows gameplay/card tests and surprise-reset safety remain
experimental; passing protocol/OS simulation tests does not establish those.
