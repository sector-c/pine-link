# Ridge Racer V Arcade Battle: native i.LINK link (non-blocking)

2026-12-10. Experimental. Shared automatic launcher with Cobra and TC4; dedicated RRV launcher retained.

## How to run it (Windows or Linux)

1. Run `Start.cmd` first (Linux: `python -m research.native_attach --slots PATH_A PATH_B` with the two Unix PINE sockets). The dedicated diagnostic entry is `python -m research.rrv.rrv_attach`. Close other PINE clients first.
2. Start both emulators and Ridge Racer V the way you normally do: any folder
   layout, `elf=START` or `elf=boot.elf`, PINE on 28011 (player 1's cabinet)
   and 28012 (player 2's). Other ports: `--slots 28011 28012`.

PiNE.LINK reads no game files. Both cabinets must run the same RRV revision and use their correct player roles. It watches
memory over PINE and recognises RRV by its own code: the 13 library call
sites and a hash of the library and `Init_ilink` code (0x226578-0x227590,
+0x28 on the B builds) for each of the four revisions. Between the game
loading its code and `Init_ilink` starting its link (about 7 s at full speed)
it writes the shim region at 0x000C0000, reads it back, then points the 13
calls at the shim. `Init_ilink` clears its link block and stores 0x120 at
+0x20B4 before its first library call, and the receive thread at +0x80 once
the sockets exist; both are checked before and after each step, so a hook
should land before the game's first socket call; an uncertain installation is refused. The shim region and its margins must be zero before writes.

Messages, per port: `WAITING FOR EMULATOR`, `EMULATOR FOUND, WAITING FOR
GAME`, `GAME BOOTING, WAITING FOR RRV`, `PINE.LINK CONNECTED (PLAYER n, RRV3
VER. A)`, then `LINK RUNNING. CTRL+C TO STOP.` once both are hooked. Each
game runs on its own as soon as it is hooked. `PINE.LINK CONNECT FAILED. CLOSE AND
RESTART GAME TO TRY AGAIN. (CODE n)`: 1 = the game had already started its link
(PiNE.LINK was started too late), 2 = the code did not verify, 3 = the shim region or its margins were not empty, or the region did not read back. A game that is reset, closed, or loses its verified lease prints `GAME RESET
OR CLOSED. IT RECONNECTS WHEN IT BOOTS AGAIN.` and is hooked again when it
reboots; the other keeps running. Restarting PiNE.LINK while both games run can pick the hooked games back up if the revision, shim, node and counters still verify. After an uncertain routing fault, close and restart the affected games. Installation is not atomic; the PINE lease and cold checks reduce risk but do not eliminate a reset race. Logs: `~/PiNE.LINK-native-runs/<id>/events.jsonl`.

Live (Linux, RRV3 A, original START, watcher first): both hooked during boot,
SYNC in attract, linked car select (1P red / 2P blue), closing and relaunching
one emulator reconnected it, restarting the watcher picked both up again.
The integration safeguards (nonzero memory refusal, pinned process connection, matching revisions, and node/counter checks) were tested offline only. Not yet run: an RRV boot.elf (none here; Cobra's boot.elf does not boot RRV,
each game has its own), Windows.

The shared watcher uses the same RRV router and installation safeguards, refuses mixed games before hooking the second cabinet, and resumes discovery after both RRV cabinets leave. This shared-launcher integration is tested in the model memory environment only; live qualification remains pending.

The shim is shared with [Time Crisis 3](../time-crisis/tc3-native-ilink.md) since 2026-12-10: it gained a batched send (op 11) and a wake-mode word at +0x48. RRV's region image sets wake mode 0, so RRV keeps waking its receiver with the same BIOS alarm; the code RRV runs differs by one dispatch branch and a mode check, and the alarm handler moved to +0x4A0.

`stage()` (a `START.native` with the shim as an extra ELF segment) is kept for
the test bed below; the watcher replaces it for players.

## What it is

RRV links over i.LINK through Sony's EE socket library (libilsock) and the
IOP iLINK_Server / ILSOCK / ILINK modules on the dongle. The library makes one
`sceSifCallRpc` per socket call, each to its own RPC ID (0x80000B84..0x80000BC1).
On stock PCSX2x6 the IOP never completes a receive, so the link never comes up.

The earlier relay (`engines/system246_ilsock_relay.py`) copied game memory
and needed the game's ring layout, its node-ID collision and its state words.
This build works one layer lower and knows nothing about the game's protocol:

- `research/rrv/rrv_native.py stage()` writes a copy of `START`
  (`START.native`) in which the 13 library calls to `sceSifCallRpc` jump to
  `research/rrv/ilsock_shim.S`, and adds one ELF segment that loads the shim
  and its rings at 0x000C0000 (the gap between the EE kernel and the game's
  data; zero in RAM through attract, menus and a race, checked live).
- The shim answers every socket call inside the game. socket/bind/connect/
  close are a local table; send/sendto copy the datagram into a 16-slot send
  ring and return at once; recv/recvfrom take the oldest datagram from a
  16-slot receive ring. If that ring is empty, the game's receive thread (the
  only caller) sleeps on a semaphore that a BIOS alarm (every 8 hblanks)
  signals when a datagram arrives. No game thread ever waits for the host,
  which is what capped the blocking Cobra builds at 30 FPS.
- The host (`Router`) drains each cabinet's send ring over PINE, routes each
  datagram (broadcast to every other cabinet with a socket on that port,
  unicast by address) and fills the receivers' rings. It labels every
  datagram with a per-cabinet source address, so both cabinets can report the
  same local address, and writes a distinct node word (0, 1) at attach.
  Those are its only writes.
- The call sites are found by scanning for the library's RPC IDs. All four
  RRV revisions (RRV1 A, RRV1 B, RRV2 B, RRV3 A) scan to 13 sites and are
  pinned in `REVISIONS`. Only RRV3 A has run live.

With a staged START, start order does not matter: the game boots and runs single until the
host attaches (sends past the full ring are dropped, as on an unplugged
cable), and links within a second once it does.

## Live results (Linux, 2 × PCSX2x6 v0.2.22, software renderer, 4-core host)

| Run | Result |
|---|---|
| Attract, 90 s | SINGLE -> SYNC (state 3) on both within 1 s of attach; "Link" lit; 2,282 / 2,292 datagrams, none dropped |
| Full speed, linked car select and race | car select shows 1P red / 2P blue on each side; race with the other car visible and tagged 1P/2P; 0 dropped |
| Half speed, fresh boot, host attached during boot, 418 s | coin-up, car and course select, a full race to time-up, CONTINUE screen in step (PLAYER 1 / PLAYER 2), back to attract still in SYNC; 11,938 / 11,934 datagrams each way, 0 dropped, 0 shim faults |
| Half speed (NominalScalar 0.5), race | linked: FPS = VPS = 30 on both (one sample 25-29 on PCB2); after stopping the host mid-race: the same 26-30. 30 datagrams/s each way = one per frame |

At full speed this host cannot run two software-rendered cabinets at 100%
(34-90% speed in a race, CPU bound; a single cabinet holds 60 FPS). RRV keeps
the two cabinets in step, so the faster one renders at the slower one's rate
(FPS below VPS on PCB1 only while PCB2 was slower). At half speed, where both
keep up, linking costs nothing measurable. A full-speed check on a faster
host (and Windows) is still to do.

## Use (test bed)

    python -c "from research.rrv import rrv_native as r; r.stage('START', 'START.native')"
    # point each cabinet's .acgame at elf=START.native, give the cabinets
    # different PCB IDs (TEST MODE > GAME OPTIONS, SRAM +0x38), start both
    python -m research.rrv.live_pair <PINE endpoint A> <PINE endpoint B> [seconds]

## Tests

`research/rrv/test_rrv_native.py` (21 tests): the shim in Unicorn with a
model BIOS (local socket calls, send/sendto ring layout, full-ring drop,
oversized-send fault, recv/recvfrom reply formats and truncation, sleep and
wake on an empty ring, semaphore created once, alarm failure, alarm handler
re-arm/signal, address and node words, unknown RPC and bad socket faults,
socket table); the router against model guest memory (distinct nodes,
broadcast with sender labels, unicast and port filter, ordered backlog past a
full ring, fault and foreign-write stops, code change); staging (region
image, .hex reproducible from the .S, all four STARTs scan to the pinned
sites and stage with only the 13 call words and the program header changed;
set `RRV_STARTS` to a folder with the STARTs).

## Not done yet

- Production hub integration. The shared and dedicated native launchers are available; Windows live qualification is pending.
  PCB ID still has to be set per cabinet in TEST MODE.
- Full-speed check on a host that can run both cabinets at 100%.
- Long sessions, several races in a row, quitting one side mid-race.
- RRV1 A/B and RRV2 B live runs (static only).
- Other libilsock games: TC2/TC3 use the 0x7655xxxx IDs (same layout, plus
  no-wait send 0x76550730); they need their own RPC table and a check that
  recv is only called from a receive thread.
