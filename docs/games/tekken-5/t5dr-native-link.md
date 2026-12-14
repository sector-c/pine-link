# Tekken 5 Dark Resurrection (NM00026): native Live Monitor link

Status: experimental, 2026-12-13. Live on Linux, PCSX2x6 v0.2.22, two VMs at
30% speed, through `Start.cmd`'s watcher (`research/native_attach.py`).
Windows not run yet.

Code: `research/t5dr/` (host and attach) on the shared LIBNET shim
(`research/libnet`, mailbox-table contract, tables `games/t5dr_ted1.h` and
`games/t5dr_tedl.h`).

## Use

1. Run `Start.cmd` first (Linux:
   `python -m research.native_attach --slots /path/cab.sock /path/monitor.sock`).
2. Start the cabinet (TED1) and the Live Monitor (TEDL) emulators. Either can
   be on either port; the build in memory decides the role.
3. Each port prints `PINE.LINK CONNECTED (TEKKEN 5 DR CABINET, 192.168.23.1)` or
   `(TEKKEN 5 DR LIVE MONITOR)`, then `LINK RUNNING`.
4. Start a VS match on the cabinet. The monitor shows it with LIVE on screen.

The hook goes in between the game's code loading and its first network call
(about 50 s of a 30%-speed boot, so about 15 s at full speed). If the game had
already started its network, the port prints CONNECT FAILED (CODE 1); restart
that game. A game that is closed or reset is hooked again when it boots; the
other game sees its connection end and keeps running.

`PINE_T5DR_COMPLETION=poll` picks the shim's poll build instead of the default
blocking one. Don't use it for real play: the poll build gives up on a call
after 30 s, and the monitor's accept and receive calls wait longer than that.

## What runs where

Both games keep running their own network code: the "own IP in 192.168.23."
gates, the monitor's listen, accept and receive thread, REJECTED for a second
connection, and the feed itself. PiNE.LINK writes no game state.

- **Guest:** the shared LIBNET shim replaces each game's `sceSifMCallRpc`
  (TED1 `0x32AC10`, TEDL `0x3311B0`, 624 bytes). Each call claims one of 16
  64-byte mailbox slots at `0x000C0000`, publishes op, sizes and buffer, and
  blocks on a semaphore. An alarm from the game's own timer library
  (`SetTimerAlarm`) checks for the host's ack every 0.5 ms. This was confirmed
  live: every call completed, and no slot faulted.
- **Host:** `t5dr_native.Router` scans each game's 16 slots every tick and
  answers as the IOP's INET stack would. It provides one virtual interface on
  192.168.23.0/24 (monitor .9, cabinets .1 and up) and TCP byte streams between
  the games. A cabinet's connect to 192.168.23.9:10009 completes the monitor's
  waiting accept.

### Replies the games need [L]

| op | reply |
|---|---|
| 30, 32, 0x32, 0x33 | `0` |
| 0x34 | `0` + 60 zero bytes (left unanswered, the game stalls at boot) |
| 8 | `1, iface` |
| 0x35 | `0, 3` |
| 9 | selector 9: `0, 9, 16` + address token; other selectors: `eth0` |
| 7 | `0,0,0,0,0` + dotted IP string |
| 6 | address token for a dotted name; `-1` otherwise (ALL.Net `naominet.jp` does not resolve) |
| 0x21 / 0x22 | `1, iface` |
| 0x23 | events 1 and 3 once, then "no event" after 0.5 s |
| 1 create | the new socket id |
| 2 open | active: `0` once a listener takes it, `-1` after 0.4 s. Passive with timeout 0 (libinsck's listen backlog): `-500` (in progress) at once. Passive with timeout -1 (accept): blocks until a cabinet connects |
| 4 recv / 5 send | byte streams. recv blocks until there is data, or returns 0 at end of stream |
| 3 / 15 close, abort | `0`; the peer's recv sees end of stream |
| 19 control | code 1: 76 bytes of socket info (local address +0x10, local port +0x20, remote address +0x24 with the IP byte-reversed at +0x28, remote port +0x34, state +0x38). Other codes are echoed back |

### Late replies

The host writes a reply only while the slot still holds the same call. Just
before writing, it re-reads the slot's sequence, ack, fault, context and
buffer. It writes the body and result first and the ack last. In the blocking
build a call can't end without the ack, except on a kernel error, which faults
the slot. So the gap between that check and the write, which PINE can't make
atomic, only matters if such a fault lands in it.

## Live results (2026-12-13)

Run through `research.native_attach`, both VMs at NominalScalar 0.3:

| | |
|---|---|
| boot | both games hooked about 50 s before their first call; the monitor reached listening (mode 3) on its own |
| match | monitor LIVE (mode 10) 10 s after the cabinet connected |
| gap, newest received cab frame minus played frame | 23 to 26 frames over 3 minutes, flat (about 0.4 s at 60 fps) |
| libnet calls served | about 700 per game in 6 minutes; 0 slot faults, 0 late replies |
| monitor closed mid-match and restarted | the cabinet kept playing; the monitor was hooked again at boot and listened again. The cabinet's next VS match connected to it and went LIVE (gap flat at 54 frames that match) |

The gap's size depends on where playback started (23 to 33 frames in the first
matches, 54 in the match after the monitor restart), but within a match it
doesn't grow. That confirms the 13 to 15 s delay seen with the old relay came
from the monitor VM running slower than the cabinet. It wasn't designed in
(see `t5dr-live-relay.md`).

## Not done yet

- Windows run.
- Two cabinets to one monitor. The monitor's own code should answer the
  second one with REJECTED, but that hasn't been run.
- A fast path for sends (the mailbox-table contract has none). Every send is a
  host round trip, which kept up at 30% speed.
