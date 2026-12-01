# PiNE.READER automatic activation, experimental opt-in

The normal PiNE.LINK discovery hub now supervises explicitly permitted Cobra EX/JP reader processes
**only** with explicit `--reader-auto`. It does not enable a reader for every
arcade game or modify any PCSX2 executable. The default hub behavior remains
unchanged. Linux-only, reader-first Cobra multiplayer is available as an
**experimental** simultaneous `--reader-auto --cobra-auto` opt-in after both
cabinet readers authenticate; original paired gameplay still needs testing.

## Numbered player cards and operator selection

The built-in virtual reader treats `card.bin` as a **reserved, zero-byte
blank-card marker**, not a fabricated magnetic track. New gameplay-created
cards start at `card.bin.1`, then `card.bin.2`, etc. Each EX/JP game
revision and cabinet slot has its own inventory. A preexisting legacy
69/138/207-byte `card.bin` is moved to the next free numbered name at
reader/inventory initialization; player files are never overwritten by
migration. Invalid legacy files and symlinks fail closed. Back up portable
card directories before upgrading from earlier releases.

**One preselected player per cabinet (CLI):** For example, on Windows:

```powershell
python pine_link.py --reader-auto --confirm-disposable --slots 28011 28012 --reader-card 1:card.bin.4 --reader-card 2:card.bin.1
```

Use `--reader-card 1:blank` to begin with an unregistered card in cabinet
1. On Linux, use absolute Unix PINE sockets in `--slots` and omit the
Windows disposable flag. Card selectors require the included Python
reader, not `--reader-exe`. No automatic selection occurs if the flag
is absent. Files must already exist as safe, complete numbered player
cards; invalid names or unavailable files fail before the model starts.

**Optional desktop picker:**

```powershell
python pine_link.py --reader-cards-ui --revision jp --slots 1 2
```

This opens independent previous/next selectors for the cabinets. Each
player card can have a 1–32-character **nickname** stored in
`card_labels.json`; card contents are never altered to change a label.
The picker writes a tiny atomic `select_card.request` marker within the
relevant slot's directory. The reader consumes it only at a safe original
status enquiry. A queued selection is not proof of insertion; it can be
held until the current read/write/print/eject finishes. A selected numbered
card is automatically inserted **only after Cobra sends a real `0x33`**;
no synthetic game command is created.

**Managed save behavior:** With an explicitly selected card (CLI or
picker), rewrites to that physical player card update the same numbered
`.bin` atomically, preserving the previous 69/138/207-byte contents in
`card.bin.N.bak`. New dispensed cards always get the next free number;
`blank` selection follows the newly issued card. Without an explicit
managed selection, manual `insert_card.request` preserves the older
research service-menu behavior: a rewritten source card is saved as a new
numbered snapshot rather than overwriting the source. This protects the
previously qualified JP transfer/restore research sequence until the
new managed-mode service flow can be retested end-to-end.

**Limitations:** The named selection is per configured PiNE.LINK slot,
not a physical PCB identity inferred from guest RAM. The GUI is a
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

By default, reader storage is **portable**: beside `pine_link.py` or the packaged
PiNE.LINK executable, under `reader/games/<protocol-id>/slot-N/cards/`.
For example:

- Cobra EX: `reader/games/cobra.ex/slot-1/cards/card.bin`
- Cobra JP: `reader/games/cobra.jp/slot-1/cards/card.bin`

Every game protocol (including its exact revision) and every cabinet slot
has an independent storage folder. The default does **not** use AppData or
depend on the launch directory. `--reader-state-dir PATH` can override
the portable base folder on either operating system. Existing saved cards
survive game shutdown and reconnection.

**Existing card migration:** Earlier Windows releases stored EX cards at
`%LOCALAPPDATA%/PiNE.LINK/reader-auto/slot-N/cards/` and JP cards at
`%LOCALAPPDATA%/PiNE.LINK/reader-auto/slot-N/cobra.jp/cards/`. This
release does not delete, relocate, or overwrite existing files. If you
want to retain older cards, stop PiNE.LINK, back up those folders, and
copy their files into the new `reader/games/cobra.ex/slot-N/cards/` and
`reader/games/cobra.jp/slot-N/cards/` folders respectively. Do not
combine EX/JP data or multiple cabinet slots.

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
