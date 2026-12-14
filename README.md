<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./img/logo-white.svg">
    <source media="(prefers-color-scheme: light)" srcset="./img/logo-black.svg">
    <img alt="PiNE.LINK" src="./img/logo-gray.svg" width="400">
  </picture>
</p>


# PiNE.LINK

PiNE.LINK links two (or more) independent PCSX2 / PCSX2x6 instances so that
PlayStation 2 and Namco System 246/256 games can play linked, as they would
over i.LINK or a cabinet network. It talks to each emulator only through
[PINE](https://github.com/GovanifY/pine): no emulator build, modified disc or
patched game file is needed. It does not configure controllers, lightguns or
displays.

It links games in two ways:

- **Native link** (`Start.cmd`, preferred). As each game boots,
  PiNE.LINK points the game's own network or i.LINK library calls at a small
  in-memory shim. The game keeps running its real link code at its own frame
  rate, and PiNE.LINK only moves the datagrams between emulators.
- **Relay** (`START_RELAY.cmd` / `python pine_link.py`). The older path: PiNE.LINK
  polls each game's send buffers over PINE and writes them into the other
  game's receive buffers. It needs per-game memory layouts and is sensitive to
  emulator speed.

[Developer overview](docs/project/developer-overview.md) · [Documentation index](docs/README.md) · [Two-cabinet setup](docs/link-setup.md) ·
[Compatibility list](docs/compatibility.csv) · [Release notes](RELEASE_NOTES.md)

## Supported games

All links are experimental. "Live" means a linked session was run on Linux;
Windows is not yet qualified for most games.

| Game | ID | Native (`Start.cmd`) | Relay |
| :--- | :--- | :--- | :--- |
| Cobra: The Arcade | NM00021 EX (CBR2) / JP (CBR1) | [yes](docs/games/cobra/cobra-native-attach.md), link only by default | `START_RELAY.cmd` (Windows EX), `--cobra-auto` |
| Time Crisis 3 (arcade) | NM00012 JP / EX / US | [yes](docs/games/time-crisis/tc3-native-ilink.md) | [`--tc3-link`](docs/games/time-crisis/tc3-tc4-arcade-link.md) |
| Time Crisis 4 (arcade) | NM00032 | [yes](docs/games/time-crisis/tc4-nonblocking-completion.md) ([Windows beta](docs/games/time-crisis/tc4-windows-native-beta.md)) | no |
| Ridge Racer V Arcade Battle | NM00001 | [yes](docs/games/ridge-racer-v/rrv-native-ilink.md) | [`--rrv-link`](docs/games/ridge-racer-v/rrv-ilink-relay.md) |
| Tekken 5 DR (cab to Live Monitor) | NM00026 TED1 + TEDL | in progress | [`--t5dr-live`](docs/games/tekken-5/t5dr-live-relay.md) |
| Time Crisis II | SLUS-20219 | [yes](docs/games/time-crisis/tc-ps2-native-ilink.md) | hub |
| Time Crisis 3 | SLUS-20645 (relay also SLPS-25290) | [yes](docs/games/time-crisis/tc-ps2-native-ilink.md) | hub |
| Silent Scope 2: Dark Silhouette | SLUS-20243 | [yes](docs/games/silent-scope-2/ss2-native-ilink.md) | [hub](docs/games/silent-scope-2/ss2-experimental-testing.md) |
| Gran Turismo 3: A-Spec | PBPX-95503 (USA 1.10) | [yes](docs/games/gran-turismo-3/gt3-native-ilink.md) | [hub](docs/games/gran-turismo-3/gt3-pine-relay.md) |

Use either the native link or the relay for a game, never both at once.

## Quick start: native link

Requires Python 3.10+ (standard library only).

1. Give each emulator its own settings, SRAM and PINE port: player 1's
   cabinet on **28011**, player 2's on **28012**. Set each game's own side or
   cabinet setting as described in [link setup](docs/link-setup.md).
2. Run `Start.cmd` first (Linux:
   `python -m research.native_attach --slots /path/pcb1.sock /path/pcb2.sock`).
   Close any other PINE tool first.
3. Start both emulators and the game the way you normally do. Each port
   prints `PINE.LINK CONNECTED (...)`, then `LINK RUNNING` once both are hooked.

If a game was already past its link setup, the port prints
`PINE.LINK CONNECT FAILED. CLOSE AND RESTART GAME TO TRY AGAIN. (CODE n)`.
Restart that game, not PiNE.LINK. Codes and messages:
[attach messages](docs/hub/attach-messages.md). Run logs go to
`~/PiNE.LINK-native-runs/<id>/events.jsonl`.

Game notes:

- **Cobra:** cabinets must be a Cobra (PCB1) and Lady (PCB2) pair with identical
  game and coin settings. Cards and printing are handled by PCSX2x6 v0.3.0+; legacy PiNE.READER requires `--readers`.
- **Time Crisis 3 arcade:** tick "Link as 2P" on player 2's emulator.
- **PS2 Time Crisis II / 3:** can also be hooked later, at the title screen or menus.
- **Silent Scope 2:** set Link ID Player1 / Player2 (Options > System Settings), then Linked Play on both.
- **Gran Turismo 3:** Arcade > i.LINK Battle on both; port 28011 is console 1.

## Legacy relay hub (being phased out)

Native is now the default Windows startup. `START_NATIVE.cmd` remains an alias
for `Start.cmd`. Existing relay commands must use `START_RELAY.cmd` or
`python pine_link.py`; their options are not accepted by the native launcher.
The legacy engines remain available during native qualification, including
Japanese retail TC3 and Tekken Live Monitor coverage. Native startup uses two
explicit ports (28011/28012 by default); it does not use the relay hub's
eight-slot discovery or `[PiNE.HUB]` settings.

```text
python pine_link.py                    # scan slots 7651-7658
python pine_link.py --slot 28011       # eight slots from 28011
python pine_link.py --slots A B ...    # only these endpoints (ports or Unix sockets)
python pine_link.py --check-config     # print resolved settings, no connections
python pine_link.py --list-protocols
```

On Windows, `START_RELAY.cmd` starts the hub with the Cobra EX link enabled
and PiNE.READER disabled by default, using the slots in `pine_link.ini`
(28011-28018). The hub pairs matching retail TC2, TC3, SS2 and GT3 guests
and fingerprinted arcade cabinets on separate slots. On Linux, stock PCSX2
usually exposes PINE as a Unix socket: pass the socket paths to `--slots`, or
set `node_1 = ...` in `[PiNE.HUB]`. See
[automatic slot discovery](docs/hub/automatic-slot-discovery.md).

Retail relays are driven by data-only `protocols/*.protocol` files (format:
[PROTOCOL_FORMAT.md](PROTOCOL_FORMAT.md)). Both consoles must match the same
serial, CRC and revision; otherwise nothing is written.

## Cobra cards on PCSX2x6 v0.3.0+

Use the emulator's built-in card reader and printer. PiNE.LINK now handles
the link only by default; it does not change emulator reader settings.

For older builds, opt into PiNE.READER with `Start.cmd --readers` or
`START_RELAY.cmd --windows-normal --reader-auto`. On v0.3.0+, disable the
emulator's reader before opting in so two readers do not answer the game.
`--no-readers` remains accepted for compatibility.

## Legacy PiNE.READER cards and printing

PiNE.LINK includes a standard-library emulation of Cobra's C1231LR card
reader-writer and card printer, so no YACardEmu build is needed.

- Cards are stored beside PiNE.LINK under `reader/games/cobra.ex/cards/` and
  `reader/games/cobra.jp/cards/` (`card.bin.1`, `card.bin.2`, ...).
- Pick a card per cabinet with `--reader-card 1:card.bin.2`, swap live with
  `START_RELAY.cmd --card-swap 2:card.bin.3 --revision ex`, or use the desktop picker
  `--reader-cards-ui`.
- At "PLEASE INSERT GAME CARD", shoot YES to insert the selected card.
- `--reader-capture-prints` saves each print as `card.N.png` using the shared
  card art in `reader/games/cobra/designs/`.

Details: [card readers](docs/peripherals/reader/pine-reader.md),
[reader operation and shared cards](docs/peripherals/reader/pine-reader-auto-activation.md),
[card art](docs/peripherals/printing/pine-card-layout-pool.md),
[print rendering](docs/peripherals/printing/pine-print-auto-render.md),
[dual reader + link design](docs/games/cobra/pine-cobra-dual-reader-link.md).

## Configuration

No configuration file is required. The optional `pine_link.ini` holds the hub
base slot, scan intervals, protocol lookup and Cobra opt-ins.
`--config PATH` selects another file. Network play between PCs is not
implemented.

## Repository layout

```text
Start.cmd               native link launcher (research/native_attach.py)
START_NATIVE.cmd        compatibility alias for Start.cmd
START_RELAY.cmd, pine_link.py legacy relay hub entry point
pine_sol.py             PINE client (one persistent connection per emulator)
research/               native link: watcher, per-game attach/pin modules, shims
  native_attach.py        shared startup watcher for all native games
  rrv/ilsock_shim.S       Sony i.LINK socket shim (RRV, TC3, PS2 TC2/TC3, SS2)
  libnet/                shared LIBNET RPC shim and per-game address tables
  gt3/gt3_shim.S          GT3 pdi1394 frame-exchange shim
hub/                    slot discovery, arbitration, admission, reader leases
engines/                relay engines (ring relays, GT3, RRV, TC3, T5DR)
adapters/               Cobra admission, card reader and printer emulation
protocols/              data-only game profiles for the relay
platforms/              Linux / Windows process, port and timer helpers
tools/                  offline analysis and qualification utilities
tests/                  regression tests
docs/                   user guides and protocol references
```

## Tests

```text
python -m unittest discover -v
python -m unittest $(git ls-files 'research/*test_*.py' | sed 's/\.py$//; s#/#.#g')
```

The first runs `tests/`; the second runs the native-link tests under
`research/`, which `discover` does not find. The repository contains no ISO,
BIOS, emulator binary or game asset.

## Safety

- Only run trusted protocol files: structural validation does not prove that
  a profile's addresses are right.
- Do not reset, load a save state or switch games while a relay is attached;
  stop PiNE.LINK first. If a restore cannot be confirmed, restart both emulators.
- PINE has no atomic compare-and-write. Native hooks are verified before and
  after each step, but installation is not atomic.
- Never expose PINE ports to untrusted networks.

## Acknowledgements

- [GovanifY](https://github.com/GovanifY/pine): the PINE protocol.
- [PCSX2](https://github.com/PCSX2/pcsx2): PlayStation 2 emulation.
- [PCSX2x6](https://github.com/PS2Homebrew-arcade/pcsx2x6): Namco System 246/256 emulation.

## Credits

- **Genos** logo typeface designed by Robert Leuschke; © 2011 The Genos Project Authors (OFL 1.1).

## Disclaimer

PiNE.LINK is an independent, unofficial project and is not affiliated with or
endorsed by Sony, Bandai Namco, or any other organization unless explicitly
stated otherwise. All trademarks and game titles belong to their respective owners.

## License

PiNE.LINK is licensed under the **GNU General Public License, version 3.0 only**
(`GPL-3.0-only`). See [LICENSE](LICENSE). Optional emulators and peripheral
backends are separate projects with their own licenses; see
[third-party distribution guidance](docs/project/licensing.md) before bundling
external tools or binaries.
