<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./img/logo-white.svg">
    <source media="(prefers-color-scheme: light)" srcset="./img/logo-black.svg">
    <img alt="PiNE.LINK" src="./img/logo-gray.svg" width="400">
  </picture>
</p>


# PiNE.LINK -- PINE-based, protocol-driven connectivity bridge

PiNE.LINK relays game-layer i.LINK communication between independent stock PCSX2 instances through PINE. It is not a hardware IEEE 1394 emulator. It does not manage controllers, lightguns, display configuration or input routing.

Testing snapshot: [v0.3.2 release notes](RELEASE_NOTES.md).

[Documentation index](docs/README.md)

## Supported Games

| Name | ID |
| :--- | :--- |
| Time Crisis 2 ([native](docs/games/time-crisis/tc-ps2-native-ilink.md), experimental: `START_NATIVE.cmd`) | **SLUS-20219** |
| Time Crisis 3 ([native](docs/games/time-crisis/tc-ps2-native-ilink.md), experimental: `START_NATIVE.cmd`) | **SLUS-20645** |
| Silent Scope 2: Dark Silhouette ([native](docs/games/silent-scope-2/ss2-native-ilink.md), experimental: `START_NATIVE.cmd`) | **SLUS-20243** |
| Cobra: The Arcade | **NM00021** (CBR1 / CBR2) |
| Gran Turismo 3: A-Spec ([native](docs/games/gran-turismo-3/gt3-native-ilink.md), experimental: `START_NATIVE.cmd`) | **PBPX-95503** |
| Ridge Racer V Arcade Battle (experimental, `--rrv-link`) | **NM00001** (RRV3 Ver. A live-tested; RRV1 A/B and RRV2 B statically matched) |
| [Tekken 5 DR cab to Live Monitor](docs/games/tekken-5/t5dr-live-relay.md) (experimental, `--t5dr-live [CAB... MONITOR]`) | **NM00026** (one or more TED1 Ver.B1 cabs + one TEDL Ver.B1 monitor) |
| [Time Crisis 3 arcade](docs/games/time-crisis/tc3-native-ilink.md) (experimental, native: `START_NATIVE.cmd`; relay: [`--tc3-link`](docs/games/time-crisis/tc3-tc4-arcade-link.md)) | **NM00012** JP / EX / US |

## Game-Specific Notes

| Name | Notes |
| :--- | :--- |
| Cobra The Arcade | Both cabinets need identical game and coin settings. Cabinets must be a Cobra & Lady pair to link. |

## Quick start (automatic hub)

Requires Python 3.10+ (standard library only). PiNE.LINK now starts the persistent
8-slot hub automatically; no saved cabinet group, profile launcher, or `--hub` flag
is needed. On Windows, set each emulator's PINE TCP port to the appropriate slot;
PCSX2's own default remains **28011**, so choose `--slot 28011` if the emulators
have not been reconfigured. Only loopback local PINE connections are used.

```text
python pine_link.py
python pine_link.py --slot 28011
python pine_link.py --slots 7651 7654 7658
python pine_link.py --check-config
python pine_link.py --list-protocols
```

On Windows, double-click **`Start.cmd`** for the automatic detection beta. The hub pairs compatible retail TC2, TC3, SS2 and GT3 guests and matching fingerprinted RRV cabinets using separate PINE slots. For RRV, set the two PCB IDs to LEFT and RIGHT before linking. GT3 pairs the same way as TC2/TC3 (experimental, see below). Arcade TC3 reports its region and explicit link command. Arcade TC4 supports fingerprint detection. Windows RRV pairing still needs live beta testing.

The launcher also starts Cobra
card readers, card writing, PNG print capture, and EX/JP cabinet linking enabled.
It uses the configured slots (shipped INI: 28011–28018), and shares each
cabinet's existing PINE connection between its reader and the game relay.
Start PiNE.LINK first, then cold-boot separately configured cabinets.
Explicit CLI arguments retain their previous behavior; use
`Start.cmd --windows-normal --slot 28011` to override the slot range
while retaining the full feature set, or `Start.cmd --hub` for the previous
unqualified hub. The console remains open if startup fails.

The first command scans `7651` through `7658`; `--slot` generates eight consecutive
slots, while `--slots` scans only the listed endpoints, in the supplied order.
Disconnected or missing middle slots are harmless. The eight positions are hub
node labels, not native player/cabinet IDs or proof of a compatible game. CLI
values override the optional `[PiNE.HUB] base_slot` setting in `pine_link.ini`.

**Linux:** Stock PCSX2 often exposes PINE through Unix sockets, not numeric
TCP ports. Use actual sockets with `--slots /path/to/pcsx2.sock ...`, or set
`node_1 = unix-dir:vm1/run` etc. in `[PiNE.HUB]`. A numeric slot is a loopback
TCP endpoint even on Linux; no global Unix-socket enumeration is implied.

On Linux, supported retail TC2/TC3/SS2/GT3 two-console relays are admitted by the
hub when two compatible running VMs are present. The existing signature,
readiness, identity and rollback checks remain mandatory. Cobra stays discovery-only unless `--cobra-auto` is explicitly
selected for verified eligible local cabinets. On Windows, automatic pair relays require corroborated endpoint processes. The historical two-client supervisor is still
accessible via `--legacy-pair` or two positional endpoints:

```text
python pine_link.py --legacy-pair
python pine_link.py 28011 28012
python pine_link.py /path/to/pcb1.sock /path/to/pcb2.sock
```

For diagnostics, `--seconds N` limits runtime and `--scan-interval N` adjusts
hub discovery. `--protocol-dir PATH` selects trusted game protocol definitions.
`--check-config` never opens a PINE connection. Never expose PINE ports to
untrusted networks. See [automatic slot discovery](docs/hub/automatic-slot-discovery.md).

For the included NTSC-U and experimental NTSC-J Time Crisis 3 profiles, navigate both games to Arcade mode and wait for LINK to become available. Select LINK on both, then select Story Mode on the first console. No lightgun or controller configuration is performed by PiNE.LINK.

For experimental Time Crisis II (USA), start both games, enter Arcade, wait for the bridge to establish nodes 0 and 1 (readiness 3), select LINK on both, and select Story Mode on the first. The LINK menu should identify left (Keith) and right (Robert).

For experimental Silent Scope 2 (USA), use two independent emulator profiles with complementary Link IDs (Player1 and Player2 in Options > System Settings > Link ID), then select Linked Play and the same game mode on both consoles. The ordinary CLI automatically selects the SS2 relay for the exact supported revision. See the [SS2 experimental testing guide](docs/games/silent-scope-2/ss2-experimental-testing.md) for controller setup, preflight and evidence to collect. Linux live-tested; Windows live qualification remains pending.

## Windows Cobra EX/JP link + two independent card readers

**Normal operation:** the maintainer reports successful testing of the combined
Windows EX mode. Double-click `Start.cmd`; the separate test launchers are no
longer required for link, card handling or printing. The same admission,
reader handshake, process generation, native role and one-time arm guards
still apply. Matching EX or matching JP cabinets are eligible for Windows linking.
The maintainer verified EX on Windows and JP on Linux. JP awaits live Windows testing.
EX/JP readers can operate independently. More than two matching cabinets cannot form a
combined link cohort. No emulator is launched by the normal hub.

For an optional **Windows research test**, `TEST_COBRA_ALL.cmd` first verifies
that both emulator executables and both EX `.acgame` manifests exist, and
refuses to reuse a currently running PCSX2x6 process. After explicit confirmation,
it launches `Start.cmd` in a separate PiNE.LINK console, then cold-boots **two
separately installed portable PCSX2x6 instances**, in that order. The hub
runs with **two** independent reader/writer instances, print capture and the
Cobra EX original link relay on ports **28011** and **28012**. Each reader
obtains its own original UART handshake before the two existing PINE reader
leases are transferred to one linked cohort. The same two pinned PINE
connections are shared by the reader workers and the game relay; do not open
competing PINE clients.

The launcher defaults to this workstation's layout:
`C:\Games\Emulators\SYS2x6\pcsx2-qt.exe` (PCB1),
`C:\Games\Emulators\SYS2x6-P2\pcsx2-qt.exe` (PCB2), and EX manifests
under `D:\Gaming\ROMs\ARCADE\SYS2X6` (main `_ACGAME`, Player2 or `_ACGAME`
for the second manifest, with checked fallbacks). All four locations can be
overridden by setting `COBRA_P1_EXE`, `COBRA_P2_EXE`, `COBRA_P1_ACGAME` and
`COBRA_P2_ACGAME` in the launching environment; `COBRA_GAMES_ROOT` changes
the default manifest search root. This convenience launcher does not rewrite
SRAM, dongles, `.acgame` paths, game data or PINE port settings. Both emulator
installations must already be configured for distinct PINE ports and original
PCB1/Cobra versus PCB2/Lady identities. `-portable` keeps each installation's
settings separate; the PCSX2x6 build also recognizes `portable.ini` markers.
If you want to start the emulators yourself, double-click `Start.cmd`
instead.

For a **link-only Windows control test**, `TEST_COBRA_LINK.cmd` now uses the same
two-emulator auto-launch sequence and the same checked EX manifest locations as
`TEST_COBRA_ALL.cmd`, but passes only `--cobra-windows-qualification --confirm-disposable --seconds 180 --slots 28011 28012` to PiNE.LINK. It
starts the relay first and then cold-boots PCB1 and PCB2 with their independent
portable profiles. It deliberately does **not** start card readers, card
insertion, print capture or card tracing. Stop both emulators fully between
link-only and combined tests; the one-arm-per-process restriction still applies.
This comparison isolates the native Windows Cobra link relay from reader
scheduling, not proof of fully qualified linked gameplay.

Only the original **Cobra EX** revision is admitted on Windows. The Windows
session requires two independent disposable PCSX2x6 profiles, matching EX
fingerprints, distinct corroborated Windows process generations, complementary
native PCB IDs, a verified reader handshake on each unit and a one-time
process arm. It refuses unknown games, JP, mixed revisions and missing process
identity. Restart **both** emulators after each qualification; never reset
or load a savestate during an active session. Captured cards and print images
remain in each reader's usual per-game library. A different card must be
selected for each cabinet; the shared-card lock forbids simultaneous use.

The equivalent manual command is:

```cmd
Start.cmd --cobra-windows-qualification --reader-auto --reader-capture-prints --reader-trace-cards --confirm-disposable --seconds 180 --slots 28011 28012
```

**Status:** combined Windows operation is maintainer-reported working;
the normal startup routing and existing lease-transfer and authorization
regressions have been tested with synthetic fixtures. Full independent native
Windows gameplay and concurrent reader/print qualification are not established
by these tests. The underlying relay is unchanged.
The shoot-to-insert card gate is the default built-in reader behavior.

## Cobra linked multiplayer with two independent card readers (Linux research)

**New opt-in shared PINE cohort:** On two supported original Cobra EX or JP
PCSX2x6 Linux guests, `--reader-auto --cobra-auto` starts one independent
reader per cabinet, waits for both original UART handshakes and transfers
the two **existing pinned PINE connections** to one native Cobra link relay.
The card readers have independent UART and slot-selection state, but the
bundled readers share one portable card library per exact game revision.
Player-card locks prevent concurrent insertion of the same card.

```bash
python pine_link.py --reader-auto --cobra-auto \
  --slots /absolute/pcsx2-cabinet-1.sock /absolute/pcsx2-cabinet-2.sock \
  --reader-card 1:card.bin.1 --reader-card 2:card.bin.2
```

The combined cohort is **experimental**, not yet qualified with two
simultaneously playing emulators or concurrent printer traffic. The
`Pine.call()` connection lock prevents protocol interleaving but cannot
guarantee low latency during card operations. Card model commit and writer
cleanup must finish before the cohort releases either PINE pin; uncertain
cleanup quarantines the affected combined session. Windows combination
remains disabled; Windows link-only and reader-only admission are unchanged.

See [the unified Cobra reader/link design, safety and live test gates](docs/games/cobra/pine-cobra-dual-reader-link.md).

## Shared Cobra card artwork and per-revision design overrides

PiNE.READER uses one **shared Cobra artwork pool** at
`reader/games/cobra/designs/` for both EX and JP. The bundled Cobra red,
Crystal Boy gold, and Lady blue designs are stored there only once. Each
design is an editable `.svg` plus a pre-rendered 640x1016 `.png` of the same
name; prints always use the PNG, so no extra packages are needed. To change a
design, edit the SVG and export the PNG again (Inkscape or any editor). A
custom SVG without a PNG prints on white; SVGs are never rendered by
PiNE.LINK itself. Optional custom
designs under `reader/games/cobra.ex/designs/` or
`reader/games/cobra.jp/designs/` override same-named shared designs for that
revision, or add new choices. An unchanged copy of a stock SVG there (left
behind by older versions) is ignored, so the shared PNG is still used.
On an original blank-card `0xB0` dispense, the reader selects from the
validated shared + local pool; when the genuine track is committed, that
assignment is saved in `reader/games/<game>/cards/card_layout.json`.
The EX/JP magnetic-card libraries and layout metadata remain separate.

The existing desktop card selector (`--reader-cards-ui`) can show and
override each saved player's design. Overrides do not touch their magnetic
data or change the original printer's acknowledgements; the selection
persists across returning-player rewrites. Missing SVGs or an empty pool
do not prevent normal card operation. With `--reader-capture-prints`,
PiNE.Print now automatically creates or refreshes the associated
`card.N.png` in the card folder. Missing templates render on white;
physical print coordinates remain provisional.

See [the card layout metadata and SVG pool specification](docs/peripherals/printing/pine-card-layout-pool.md).
**Returning-player card insertion.** The reader stays empty until Cobra requests a card. At the original ownership prompt, aim at **YES / PLEASE INSERT GAME CARD** and shoot to insert the selected saved card. NO, offscreen shots, and other menus do not insert cards. Ejection/removal remains automatic. Service tests and manual insertion use `Start.cmd --card-insert SLOT --revision ex` (or `jp`). Explicit fallbacks: `--reader-insert-mode manual` or `--reader-insert-mode automatic`.
See [physical reader lifecycle](docs/peripherals/reader/pine-reader-auto-activation.md).

**Reader and printer testing:** The root `TEST_COBRA_READER.cmd` launcher
runs one virtual reader and enables both `--reader-trace-cards` and
`--reader-capture-prints`. There is no separate printer session or competing
`TEST_COBRA_PRINT.cmd` launcher. This opt-in diagnostic prints only original card
command numbers (`0x10`, `0x33`, `0xB0`, `0x53`, `0x80`) and delivered
R/P/S transitions. It never prints magnetic tracks or player data. The
initial `READER CONNECTED` handshake alone does not prove gameplay's later
reader operations succeed. For first-time player registration, choose **NO**
on Cobra's "Do you have a Psychogun Card?" screen: **YES** triggers an existing
card read and a truly blank card has no registered player track.

## Sanwa card-printer font research

A newly mapped Latin font bank in a **user-supplied Sanwa supplementary flash**
contains the original 24×24 bitmap records for digits, uppercase and lowercase
Latin characters, including a deep-centered `M` unlike the shared BR/LR EPROM
font. The bank is a strong visual candidate for the narrow text on original
arcade save cards, but the firmware's precise glyph-selection path remains
unconfirmed. The [research note](docs/peripherals/printing/pine-sanwa-supplementary-flash-latin-font.md)
records byte offsets, input hashes, historical sources and a standard-library
[offline extractor](tools/recover_sanwa_flash_latin.py). No copyrighted ROMs
or font data are included. PiNE.Print's default renderer is unchanged.

## Automatic Cobra EX/JP card reader (opt-in, Linux / Windows research)

PiNE.LINK can start the original-IOP-UART C1231LR reader automatically when the
persistent hub selects a **verified Cobra EX or JP** protocol. Reader support is
**disabled by default**, and is separate from `--cobra-auto` multiplayer.
The standard-library Python reader is included in PiNE.LINK. **No YACardEmu checkout,
C++ compiler, or separate reader executable is required.** Start PiNE.LINK before
booting Cobra (see [reader auto-activation](docs/peripherals/reader/pine-reader-auto-activation.md)):

**Cobra EX and JP PRINT TEST:** The original IOP UART expects TX-empty hardware
interrupts that stock PCSX2x6 v0.2.22 does not raise. Live PINE verification
of **EX CBR2 and JP CBR1** independently established the same exact three
original IOP instruction words. For verified fresh EX/JP guests, the reader's
*single hub-leased PINE connection* installs a three-instruction, source-
guarded transmit-budget workaround. Original **EX and JP READ/WRITE,
DISPENSER and PRINT TEST** completed on the unmodified emulator using the
isolated research reader. This is an **experimental guest IOP code change**,
not an emulator binary patch. The code change remains in guest RAM until its
module reload or VM restart. PiNE.LINK refuses unexpected/previously modified
IOP code and requires a new emulator process to rearm a reader lease. See
[the EX print-test investigation](docs/peripherals/printing/pine-reader-cobra-print-test-ex-jp-control-flow.md)
and [the JP card-menu test results](docs/peripherals/reader/pine-reader-cobra-jp-card-menu-qualification.md).

**Cobra JP card-data backup/restore (Linux research):** All eight JP service-menu
functions have now been exercised. In a live follow-up, transfer of a genuine
gameplay-created card exposed an in-game backup; restore then generated a new
69-byte card whose SHA-256 exactly matched the source card, and CHECK CARD DATA
read that restored track successfully. This validates original JP service-menu
command transport and same-session data integrity, **not** reloading the restored
card in a separate gameplay session or the packaged Windows hub path. See the
[transfer/restore evidence and UART trace](docs/games/cobra/cobra-jp-transfer-restore-live-2026-12-01.md).



```sh
python pine_link.py --reader-auto --slots /absolute/pcsx2.sock
```

Optionally enable automatic PiNE.Print capture **and PNG rendering**:
the reader saves `card.N.print.json` and creates/replaces `card.N.png`
beside `card.bin.N`. If the cabinet has no SVG design, its print data
appears on a plain white, card-shaped background. Rendering is independent
of Cobra's printer acknowledgement and does not require Node.js:

```sh
python pine_link.py --reader-auto --reader-capture-prints --slots /absolute/pcsx2.sock
```

A subsequent managed player rewrite replaces the same `card.N.png`
atomically. Magnetic-only saves redraw the previous print capture using
the current `card_layout.json` selection. Card art works with the Python
standard library alone once the matching pre-rendered `.png` is placed next
to each bundled `.svg`, and the print uses it. A design you add needs a
640x1016 PNG of the same name; otherwise the print uses a white background
and PiNE.LINK prints a one-time notice. If you start the hub
with `--reader-state-dir`, copy the shared `games/cobra/designs/` folder
under that state directory too; optional per-revision design overrides may be
copied as well. Uploaded printer bitmaps render
directly; text font metrics and physical printer alignment are
**uncalibrated**, with unsupported characters marked visibly.

See [automatic PiNE.Print renderer behavior and limitations](docs/peripherals/printing/pine-print-auto-render.md).

By default virtual cards are kept **beside PiNE.LINK**, not under AppData:
`reader/games/cobra.ex/cards/` for EX and `reader/games/cobra.jp/cards/`
for JP. These are shared across cabinets of the same game revision. Private
cabinet selection and insertion requests live in
`reader/games/<game>/slots/slot-N/`. A custom `--reader-state-dir` overrides
the default. This pre-release layout does not import older per-slot directories.

**Cobra virtual player-card inventory (experimental):** `card.bin` is now
the zero-byte **blank template**, and registered players are stored as
`card.bin.1`, `card.bin.2`, etc. The first newly registered player card
becomes that cabinet's persistent default; creating additional cards does not
silently replace it. With an explicitly selected player, subsequent
magnetic updates replace that player's numbered file atomically and
keep the previous track in `card.bin.N.bak`. Unselected/manual research
insertion retains append-only snapshots to protect the qualified JP
Transfer/Restore experiments.

Select a card per independent cabinet with `--reader-card 1:card.bin.2
--reader-card 2:card.bin.5` (or `--reader-card 1:blank`). For an
optional **Next Card / Previous Card** desktop picker, launch
`python pine_link.py --reader-cards-ui --revision jp --slots 1 2`.
Player nicknames live in the shared `card_labels.json` metadata, not in magnetic
bytes. For a live, one-shot swap use
`Start.cmd --card-swap 2:card.bin.3 --revision ex` (or `--revision jp`).
Omitting `2:` targets cabinet 1. The swap queues a request without starting
another hub, and the original game `0x33` is required for insertion. A single
physical card can be selected on either cabinet, but an OS-held lock prevents
both readers from inserting/writing it simultaneously. See
[reader operation and shared cards](docs/peripherals/reader/pine-reader-auto-activation.md).
The joint Linux reader-first cohort remains an experimental opt-in via
`--reader-auto --cobra-auto`. On Windows, normal `Start.cmd` enables the
existing EX combined path with the same reader-first handoff.

**Experimental service-menu card insertion:** When Cobra displays PLEASE
INSERT CARD, explicitly create `insert_card.request` containing the saved
basename (for example `card.bin.2`) in
`reader/games/<game>/slots/slot-N/` for the desired cabinet.
When its Cleaning test displays PLEASE INSERT CLEANING CARD, create an empty
`cleaning_card.insert` file in that same slot directory. The bundled reader
consumes the request only during the matching waiting state, checks saved
card size and filename, and performs the original reader status progression.
This temporary operator interface will eventually be exposed through the GUI.
Neither marker is a magnetic card or print image. The first registered player
becomes this cabinet's default selection; an explicit card swap overrides it.
Reading a card does not overwrite its saved `.bin` file.


The original `--slot` / `--slots` arguments remain the same for the lifetime of
the hub. Each verified Cobra EX or JP guest gets a revision-isolated reader and saved-card
directory. When its VM shuts down or its reader session fails, the old reader
 detaches. Rearming currently requires a **new verified emulator process** and the
 three-second cooldown: reconnecting PINE or resetting a VM in the same process
 is not fresh-boot evidence. Unknown
games and unverified process generations never activate the reader; Windows EX/JP
remains native-emulator unqualified.
Linux uses local PINE Unix sockets. Windows 10+ uses **loopback TCP PINE ports**,
authenticated loopback TCP for its built-in reader subprocess (no Python AF_UNIX required), and an additional
`--confirm-disposable` research opt-in:

```powershell
python pine_link.py --reader-auto --confirm-disposable --slots 28011
```

**Windows launcher:** Double-click **`Start.cmd`** to start the discovery hub
with the built-in Cobra readers, print capture and EX combined link enabled.
It locates Python 3, uses your INI slots, and displays errors if startup
fails. For advanced combined options use `Start.cmd --windows-normal --slot 28011`.
The test-specific wrappers remain optional diagnostics, not prerequisites.
Cold-boot distinct emulator instances with PINE enabled and separate
PCSX2 settings/SRAM/dongles. Do not run competing PINE writer sessions
against the same emulator. Explicit research flags still retain their original
consent and platform restrictions.

The opted-in reader now borrows the **hub-owned PINE connection** under a
restricted single-node session lease instead of spawning a second emulator
PINE client. Only the isolated virtual-card model runs in a child process.
An uncertain worker shutdown quarantines the endpoint rather than reusing
an active writer. The standalone research bridge is retained separately.

On Windows, the hub must corroborate the PCSX2 TCP peer PID **and process
creation time**; it will not write when that evidence is unavailable. Windows
reset safety is not guaranteed, and native Windows PCSX2x6 card-test success
still requires on-device qualification. It may miss a guest that has already
sent its first UART initialization before the game fingerprint is visible. Restart the guest
with PiNE.LINK already running in that case. An unexpected GUI Reset during an
in-flight PINE write can still crash PCSX2x6; this is not a reset lock.
If a reader fails, retain the `READER BRIDGE ERROR` / `SESSION_FAULTED` line,
which includes the phase and most recent command IDs (not card payloads).
Use CARD READER-WRITER **READ/WRITE**, **PRINT**, **TRANSFER** and **RESTORE**
service-menu paths for reader qualification. JP's eight service-menu functions
have passed in the isolated Linux research path, including virtual printer
command/status progression. Physical printer output, calibration, automatic
operator insertion and packaged Windows live qualification are still outstanding.

## Cobra direct connection (experimental EX/JP)

On Linux, matching Cobra EX (CBR2) or JP (CBR1) cabinets can connect without the Cabinet Manager. Start two independently configured stock PCSX2x6 instances with distinct PINE Unix sockets, independent persistent data, and complementary native PCB identities. Start PiNE.LINK before or close to the two cold boots. Use disposable test profiles for now.

```text
python pine_link.py --cobra-auto --slots /path/to/pcb1.sock /path/to/pcb2.sock
python pine_link.py --hub --cobra-auto /path/to/pcb1.sock /path/to/pcb2.sock
```

The same opt-in can be set with `cobra_auto = true` in the relevant `[PiNE.LINK]` or `[PiNE.HUB]` section of the INI. The shipped default remains read-only. Native EX and JP handshakes and persistent hub restart behavior have been live-tested on Linux; extended rendered gameplay on the current direct implementation remains unqualified. Mixed revisions are rejected. Stop other PINE clients before attaching, do not reset or load savestates during a session, and fully restart both emulator processes before a new writable session. PiNE.LINK does not launch or terminate them or prepare their persistent role data.

The normal Windows launcher enables combined link and reader mode for matching EX or JP cabinets. The plain Python hub remains read-only for Cobra unless opted in. See the [direct attachment qualification report](docs/games/cobra/cobra-direct-attachment-da01.md) for test commands, evidence and limitations.

## Game profiles and portability

PiNE.LINK discovers independently configured PCSX2 instances from their PINE endpoints;
its normal hub and optional game adapters do not require a Cabinet Manager.
The obsolete Cobra and GT3 group-preparation scripts and the managed GT3
launcher have been retired.
Runtime Cobra admission code lives under `adapters/cobra/`; protocol
permissions and game revision signatures remain under `protocols/`. Optional Windows persistent-profile tools remain
separate from the ordinary hub.

## Configuration file

No configuration file is required for automatic discovery. The optional
`pine_link.ini` holds `[PiNE.HUB] base_slot = 7651`, scan intervals, protocol
lookup and Cobra's explicit opt-in. Override the base with `--slot`; override
the entire candidate list with `--slots`. If using native Linux Unix sockets,
`node_1` ... `node_8` in `[PiNE.HUB]` can still specify individual locations.
`--check-config` prints the resolved hub settings without opening connections.
`--config PATH` selects another INI (an explicitly missing path is an error).

Legacy `[PiNE.LINK] pine_slot` and `second_pine_slot` keys are read only by
`--legacy-pair` or the historical positional pair route, which still has the
old `28011`/`28012` fallback. They do not override the new eight-slot range.
PiNE.LAN host/join remains unimplemented and its legacy CLI still exits safely
without launching a network transport.

## Persistent PINE transport (v0.3.2)

The client keeps one synchronized connection per emulator instead of opening a new TCP socket for every IPC request. This addresses suspected Windows ephemeral-port exhaustion observed as WinError 10048 in v0.3.1. A transport error invalidates the socket; the next explicit request may reconnect, but failed writes are never automatically replayed. Connections close on orderly exit after session cleanup. PCSX2 serves one PINE client at a time, so close other PINE tools (including camera tools) before running the bridge. After an unconfirmed restoration, restart both emulators before retrying. Windows live validation is pending.

## Architecture

**PiNE.SOL (Socket Object Localizer)** is the local emulator access library (`pine_sol.py`): persistent PINE IPC, memory reads/writes and identity queries. Existing scripts importing the old `pine_client` public API continue to work through a compatibility shim. This is a component rename, not a new transport or a change to PCSX2's PINE protocol.

```text
pine_link.py                    automatic hub entry point; legacy pair compatibility
pine_link.ini                   editable defaults
pine_config.py                  legacy two-peer and reserved LAN configuration
pine_lan/                       PiNE.LAN configuration/interface foundation (no transport)
pine_sol.py                      PiNE.SOL: local PINE transport and identity queries
pine_reader.py                   PiNE.READER: experimental Sanwa card reader (standalone, opt-in)
hub/                           eight-slot discovery, arbitration and retail admission
pine_client.py                  legacy compatibility imports
protocol_registry.py            strict profile validation and runtime lookup
virtual_nodes.py                session-local virtual bus allocation
engines/
  node_binding.py               verified EE identity binding and rollback
  ee_ring_relay.py              reusable two-node EE ring relay
  gt3_pine_relay.py             GT3 i.LINK relay over PINE (no compiled helper)
protocols/
  gt3.u.110.protocol US A-spec PBPX-95503 v1.10 (experimental)
  ss2.u.protocol    US retail SLUS-20243 (experimental)
  tc2.u.protocol    US retail SLUS-20219 (experimental)
  tc3.u.protocol    US retail SLUS-20645
  tc3.j.protocol    Japanese retail SLPS-25290 (experimental)
reports/                        evidence and test logs
tests/                          automated regression tests
```

The hub scans `protocols/*.protocol` on every idle discovery cycle. It builds the supported-game registry from validated file content, not filenames or a hardcoded game list. Both console identities (serial, executable CRC, revision) must match the same entry, and both VMs must be running. A mismatch, missing endpoint or unsupported revision causes the supervisor to keep waiting without writing game memory. The selected profile is an immutable session snapshot: edits or additions take effect when discovery resumes, not midway through gameplay. Duplicate valid identity tuples or protocol IDs are disabled rather than resolved by filename order.

Each `.protocol` is plain UTF-8 JSON. The profile defines engine selection, signatures, memory locations, packet framing and checksum, node assignment, timing and non-executable research notes. See `PROTOCOL_FORMAT.md` for field definitions and extension procedure. No executable scripts or arbitrary import names are loaded from profiles. Only known engines are supported. A title that uses another transport or queue lifecycle may need a new shared engine or schema revision. There is no claim that every i.LINK game uses TC3's packet format.

## Virtual nodes

Node allocation is independent of the game. Schema 2 profiles specify a sequential allocation and an explicit identity binding; schema 1 profiles remain readable. The virtual bus reserves physical ID 63 for broadcast and supports allocation of up to 63 unique nodes in memory, but each retail ring relay still supports exactly two consoles; the hub can discover eight. Node assignments are fixed for the lifetime of a session; no live renumbering or hardware bus reset is implemented. The binding verifies all peers before writing, waits for native publication of the assigned identities, checks for drift during relay, and restores attempted patches after the relay workers stop. Virtual bus addresses are descriptive, not an implementation of the IEEE 1394 hardware.

## Time Crisis 3 Japanese support

The standalone Japanese retail edition (SLPS-25290 / 7281FD94 / 1.00) has a relocated EE memory map and byte-identical IOP modules. The experimental profile reuses the US relay engine. Static analysis, live native packet checks, reversible node binding and a 35-second two-console LINK discovery/relay test passed (3487 published groups, both reached readiness 3 and LINK became selectable). Japanese linked combat and transitions remain unqualified. The GunCon2 bundle SLPS-25289 is provisionally expected equivalent but not automatically admitted until its CRC and binary signatures are verified. Both endpoints must match the same exact profile; no cross-region compatibility is claimed. See [comparison evidence](reports/tc3-japan-comparison.md).

## Time Crisis II US support

The original US Time Crisis II revision (SLUS-20219 / D5D560FF / 1.00) uses the same record framing, ring capacity and node-binding mechanism as TC3 but at distinct EE addresses. `tc2.u.protocol` uses the unchanged relay engine. A 35-second stock PCSX2 Linux two-console test reached readiness 3 on both, entered LINK with left/right roles and published 3389 groups; restoration was verified. Sustained combat, transitions and Windows validation remain pending. See [TCII research evidence](reports/tc2-us-ilink.md).

## Silent Scope 2: Dark Silhouette (USA, experimental)

Native link (experimental): run `START_NATIVE.cmd` first, start both games, set Link ID Player1 on one console and Player2 on the other (Options > System Settings), then **Linked Play** on both. SS2 uses Sony's i.LINK socket library like Ridge Racer V, so it shares the in-memory socket shim: the game never waits for PiNE.LINK and runs at its unlinked frame rate. See [SS2 native i.LINK](docs/games/silent-scope-2/ss2-native-ilink.md). Use either the native link or the relay below, not both at once.

The exact original retail revision SLUS-20243 / 6689682D / 1.00 uses the dedicated schema-3 SS2 engine, relaying native 744-byte messages as two 492-byte records. No executable patches or IOP modifications are used. Stock Linux PCSX2 2.9.129 tests demonstrated repeatable cold-boot detection, linked Story and Forest Duel entry, matching timeout/continue progression, an independent 200-point enemy elimination, a native remote PARTNER'S SHOT notification and removal of corresponding target indicators. Direct remote enemy death verification, repeatable damage synchronization, complete matches, mission transitions and live Windows are not yet qualified. Full repository regression passed on Linux (159 tests) before integration. The bridge is experimental, not hardware-accurate or frame-locked.

Set complementary native Link IDs and matching modes. Optional read-only preflight: `python tools/ss2_preflight.py 28011 28012 --samples 20` (use actual Unix socket paths on Linux). Stop other PINE clients before preflight. Stop PiNE.LINK before either VM resets or loads a save state; restart both after an interrupted match or uncertain publication. See [tester guide](docs/games/silent-scope-2/ss2-experimental-testing.md), [release qualification](docs/games/silent-scope-2/ss2-release-candidate.md) and [research report](reports/ss2-us-ilink.md).

## Gran Turismo 3: A-Spec (USA 1.10, experimental)

Native link (experimental): run `START_NATIVE.cmd` first, start both games, then **Arcade > i.LINK Battle** on both. A small in-memory shim takes over GT3's race frame exchange and lobby messages, so races run in step at the emulators' own frame rate. See [GT3 native i.LINK](docs/games/gran-turismo-3/gt3-native-ilink.md). Use either the native link or the relay below, not both at once.

GT3 US A-spec v1.10 (PBPX-95503 / CRC 8AA991B0) also links through the normal hub, like TC2 and TC3. Start two emulators with their own PINE slots and the original disc, run `python pine_link.py` (or `Start.cmd` on Windows), then choose **Arcade > i.LINK Battle** on both consoles. Nothing is compiled, installed or allocated in the guest, and the emulators do not need to be paused or launched by PiNE.LINK.

The `gt3-pine-relay-v1` engine writes what a real i.LINK bus would have produced into EE memory: the bus status block (Console IDs 1 and 2), each console's lobby and menu messages into the other console's message queue, and each console's race frame into the other's receive slot. Its only code write is one immediate at four PFIS call sites (reply size 0x3E0 to 0x7C) while a race runs. It is verified before writing, read back, and restored when the race ends or PiNE.LINK stops. If it cannot be confirmed restored, the hub stops pairing and asks for an emulator restart.

Status: experimental. On Linux, two stock PCSX2 instances went from the lobby (about 320 menu messages each way) into a live two-car race. Full races to the results screen, quitting from either side, long races, Windows and more than two consoles are not yet qualified. The earlier managed installer route (32 KiB compiled EE adapter, `[PiNE.GT3]`, `--gt3`, `--gt3-hub`) has been removed; an old `[PiNE.GT3]` INI section is ignored. See [GT3 PINE relay](docs/games/gran-turismo-3/gt3-pine-relay.md). Historical evidence for the old route stays under `reports/`.

## Safety and limitations

- Only install trusted profiles whose memory locations and patches you have verified against the exact original executable. Structural validation is not proof that a profile is correct or benign.
- The bridge verifies signatures, waits for changing checksum-valid data, assigns a temporary secondary-node instruction patch and verifies publication of the expected node. It relays both directions; the destination's queue count is written last.
- On orderly termination both relay workers are joined before patch restoration. If restoration cannot be verified, the supervisor stops and instructs the user to restart affected VMs. An emulator crash, forced process kill, reset or game change can prevent restoration. Do not switch games, load save states or reset an emulator during an attached session; stop the bridge first. If uncertain, restart both emulators.
- PINE does not provide atomic compare-and-write or a coherent guest-frame snapshot. A game change between validation and writing remains a race; duplicate or partially sampled records remain possible. The supported engine requires two distinct endpoints. Do not point both endpoints at the same VM.
- v0.1 was tested in cooperative combat and an assisted area transition (see historical report). v0.2 was validated with automated regression tests and live read-only discovery against two stock PCSX2 instances; it has not undergone a new linked gameplay run. v0.3 passed the 41-test regression suite and a bounded live identity-only test (nodes 0/1 published and both original instructions restored), not a new linked gameplay test. Windows transport, stage-to-stage transition and a full campaign remain unqualified. The synthetic test profile is a test fixture, not evidence of support for additional titles.

## Network multiplayer (deferred; LAN-first)

The immediate priority is reliable same-machine multiplayer and broader game compatibility. Network development is deferred. When resumed, LAN is the intended officially supported network mode, subject to real two-machine gameplay qualification. Direct internet play using the same network transport may be offered experimentally, with no guarantee of synchronization or connectivity and no WAN-specific release requirement. The plan is one local PINE connection per player, with authenticated, encrypted game-packet exchange between PiNE.LINK peers. No remote PINE access, mandatory server or new emulator build. See [network multiplayer roadmap](NETWORK_ROADMAP.md) for retained design and acceptance criteria. Network mode is not implemented yet.

## Potential future work (optional research diagnostics)

The immediate priority is functional, reliable same-machine multiplayer across supported titles. PiNE.LINK is not currently intended to become a comprehensive i.LINK research framework. The following ideas are deferred, not committed milestones or supported command-line options. Revisit them only if they materially help compatibility investigations and development time permits.

- [ ] Structured logging and optional verbosity (`--verbose`, `--debug`, `--log FILE`).
- [ ] Session statistics and performance counters (`--stats`): sampled packets, checksum failures, repeated samples, queue occupancy and relay intervals.
- [ ] Timestamped packet capture (`--capture FILE`).
- [ ] Read-only observation mode (`--observe`), without memory writes, node patches or relay.
- [ ] Optional protocol-defined read-only diagnostic memory watches (`--trace-state`, `--trace-nodes`).
- [ ] Cross-console timing and synchronization analysis (`--trace-timing`).
- [ ] Offline packet capture analysis.
- [ ] Structured session research reports (`--report FILE`).
- [ ] Comparison against physical PS2/i.LINK reference captures, where available.

If implemented, diagnostics should be opt-in, use bounded buffered output to minimize relay timing disturbance, and distinguish bridge-side observations from original hardware behavior. A sampled or published packet count is not proof of delivery or consumption. Normal multiplayer should remain simple and should not require research instrumentation.

## Tests

```text
python -m unittest discover -v
```

Reports are included in `reports/`. The package includes no ISO, BIOS, emulator binaries, proprietary packet dumps or game assets.

## System 2x6 research engine (read-only)

`system2x6-observe-v1` is the automatically selected read-only arcade research engine, not a playable protocol. It translates checked physical offsets into 128 MiB KSEG0 aliases, verifies eight original-code anchors for each built-in Cobra EX or JP profile, and samples communication flags, lengths and staging-buffer hashes. It never writes or relays packets. Retail 32 MiB validation is unchanged. Both revisions have live identification and observation evidence (EXP-LINK-005). Use `python pine_link.py --arcade-probe /private/profile/run/pcsx2.sock --seconds 5` (or two distinct local sockets). See [static Cobra networking report](reports/cobra-ex-link-static.md).

## Experimental Cobra EX frame relay

`engines/system2x6_frame_relay.py` is an explicit research library, not a selectable gameplay protocol. It demonstrated original cabinet recognition (both menus LINK ON 2), including timeout and reconnection, with caller-owned paused frame stepping and substituted transport completion flags. Experimental linked EX gameplay has since been demonstrated; uninterrupted real-time operation remains unqualified. No automatic writable attachment; on any failure restore/restart both disposable VMs. [Runtime evidence and limits](reports/cobra-ex-link-runtime.md).

### Cobra EX cooperative gameplay milestone (EXP-LINK-003)
Cold-boot experimental paused relay reaches native two-player selection, Normal mode, tutorial and asymmetric Story 1 combat. 3901 guarded exchanges; Cobra-only targeted input produces score500/0. Local role-bit restoration and bounded transition stepping were used; these changes were initially private test-harness evidence; subsequent library work is described below. No real-time or full-stage qualification. [Report](reports/cobra-ex-cooperative-gameplay.md).

### EX paired restore and player-control validation (EXP-LINK-004)
The experimental library now requires the previously restored native Lady role bit (base transport flags 9, not the old service-only 0x81 state). It supports bounded pending-only frame advancement, native ACK/sequence checks and a latched failure that requires both VMs to be restored/restarted. Boot both instances normally through gun/JVS initialization before loading a linked checkpoint. 100 live exchanges with exact updated code; 23 focused arcade tests pass. Both directions of original remote-player control processing verified, not shared enemy damage or uninterrupted real-time. [Report](reports/cobra-ex-restore-and-controls.md).

### Automatic arcade detection and engine routing (EXP-LINK-005)

Run the ordinary `python pine_link.py 28011 28012` (or two local Unix sockets). The supervisor reserves the Namco NMxxxxx arcade serial namespace before retail profile lookup, fingerprints the loaded CBRLOAD, rejects unknown/mixed revisions, and orders matching arcade endpoints by native PCB ID. By default it selects `system2x6-observe-v1` for `cobra.ex` or `cobra.jp`, with no guest writes. The newer direct relay is separately opt-in as described above. `--list-protocols` lists the built-in arcade profiles separately; `--arcade-probe` now auto-identifies EX/JP even with one endpoint. The older paused EX frame relay is available through an explicit library factory: `from arcade_discovery import open_experimental_relay; relay = open_experimental_relay(a, b)`. The factory preflights and returns an engine in PCB1/PCB2 order; it does not write or advance frames. Caller supplies a qualified paused frame driver, existing role initialization and disposable paired checkpoints to `relay.exchange_bounded(advance)`. JP is not supported by that paused-frame factory. At EXP-LINK-005, 50 local tests, both original live fingerprints, mixed revision rejection, reversed EX pair selection and 16 live opt-in exchanges verified. At that milestone, no general standalone arcade frame driver or real-time CLI was available. [Report](reports/cobra-arcade-discovery.md).

## Acknowledgements

- [GovanifY](https://github.com/GovanifY/pine) — Creation of the PINE protocol.
- [PCSX2](https://github.com/PCSX2/pcsx2) — PlayStation 2 emulation.
- [PCSX2x6](https://github.com/PS2Homebrew-arcade/pcsx2x6) — Namco System 246/256 emulation.

## Credits

- **Genos** Logo typeface designed by Robert Leuschke; © 2011 The Genos Project Authors (OFL 1.1).

## Disclaimer

PiNE.LINK is an independent, unofficial project and is not
affiliated with or endorsed by Sony, Bandai Namco, or any other 
organizations unless explicitly expressed otherwise.

All trademarks and game titles belong to their respective owners.

## Persistent hub alpha

The persistent hub is now the standard entry point (`python pine_link.py`), using `7651–7658` by default. Its `--hub` alias is retained for older scripts. It remains available even with no connected emulators, matches exact game identities against the trusted registry and backs off disconnected slots independently. The established two-node retail relays are admitted only for recognized compatible running pairs. Cobra remains explicitly opt-in for direct linking, and Windows' generic write restrictions remain unchanged. Historical `--legacy-pair` stays available during qualification. See [automatic slot discovery](docs/hub/automatic-slot-discovery.md) and [PH-02 setup](docs/hub/persistent-hub-ph02.md).

PH-03 adds stable configured slot numbers, node generations, observed Linux Unix peer PID/start-time identity, VM lifecycle snapshots and session-scoped transport pinning. Automatic writable admission was disabled at that milestone. See [PH-03 lifecycle verification](docs/hub/persistent-hub-ph03.md).

PH-04A automatically selects the first exact registered game revision observed in a running or paused VM. Matching nodes are eligible for later admission; other games are excluded from session leases. Reset the protocol in an interactive hub terminal with R (then Enter on POSIX), or use the hub reset-request API. Default empty-lock grace: five seconds. No writable automatic admission was enabled at that milestone. See [PH-04A arbitration](docs/hub/persistent-hub-ph04a.md).

PH-04B reuses the existing `arcade_profiles.identify()` fingerprint detector for Cobra EX and JP. The shared hub now selects, retains, suppresses and releases each arcade revision independently even when raw PINE metadata is identical. Arcade selection remains observation-only by default; the later direct Cobra integration adds an explicitly opted-in session lease and automatic relay. The existing explicit arcade tools and fingerprint/role validation remain unchanged. See [PH-04B unified identification](docs/hub/persistent-hub-ph04b.md).

## License

PiNE.LINK is licensed under the **GNU General Public License, version 3.0 only** (`GPL-3.0-only`). See [LICENSE](LICENSE) for the complete license text. Copyright belongs to the respective contributors.

Optional emulators and peripheral backends are separate projects and retain **their own licenses**. In particular, YACardEmu and its iDOLM@STER fork are licensed under GNU GPL version 2 or later; they are not automatically relicensed by PiNE.LINK. See [third-party distribution guidance](docs/project/licensing.md) before bundling external tools or binaries.
