# Tekken 5 Dark Resurrection (NM00026): cab to Live Monitor relay

Status: experimental, 2026-12-04. Linux, PCSX2x6 v0.2.22.
Engine: `system256-t5dr-live-relay-v1` (`engines/system256_t5dr_live_relay.py`).
Profile: `protocols/t5dr.nm00026.live.protocol` (schema 9, pinned to two builds).

Labels: **[S]** static (unpacked T55GAME from EE RAM dumps, Ghidra 11.4.2),
**[L]** live over PINE, **[I]** inferred, not exercised.

## What "link" means for this game [S]

Tekken 5 DR has **no cabinet-to-cabinet versus link**. Versus is two players
on one board. There is no i.LINK code. The only network is Ethernet (INET +
netcnf + `an986a.irx`, ADMtek USB-Ethernet), and it carries:

| Feature | Peer | Needs an outside server | Status here |
|---|---|---|---|
| Tekken-Net (player cards, rankings) | `tk55rpc` HTTPS RPC | yes | out of scope |
| ALL.Net (auth, billing) | Namco servers | yes | out of scope |
| UDP debug printer | 192.168.23.11 | no (dev tool) | not used |
| **Live Monitor feed** | a TEDL board on the LAN | no | **working** |

Under PCSX2x6 no network interface exists (net state `0x35CFC5C` = 4, IP
ADDRESS NONE), so the cab's `socket()` fails and the monitor never accepts.

## Builds in the NM00026 set

All three dongles report the same PINE identity: `nm00026 / 00000000 / ""` [L].
The roles are therefore told apart by instruction signatures only.

| Dongle file | Boots as | T55GAME md5 | Role |
|---|---|---|---|
| TED1 Ver.A13 | `TED1 Ver.B1` ("namco ltd.;TED;VerB1;JPN,SlotLink,...") [L] | `84c88c20...` | cab, **qualified** |
| TED2 Ver.A9 | `TED1`-identical B1 code, ID string "namco ltd.;TED;VerB1;EXP1,..." [L] | `af0118f5...` | export build, **no Live feed by design** |
| TEDL Ver.A12 | `TEDL Ver.B1`, Live Monitor with TOWER OPTIONS [L] | `02f9cd86...` | monitor, **qualified** |

**TED2 (export).** Its EE code and static data from 0x100000 to 0x3D9C00
are word for word the same as TED1's (747,264 words) [L], and all eight cab
signatures match. The difference is the region tag: at boot `0x134370` reads 4
bytes from the dongle file `PS2AC02` and compares them with XOR-hidden tags
(`JPN ` gives region 0, `EXP1`..`EXP3` give 1..3, a debug tag gives 0x80) into
`0x8C6C04` [S]. TED1 holds 0, TED2 holds 1 [L]. The cab relay manager only runs
when `0x8C6C04 & 0x7F == 0` [S], so on TED2 a VS match sets `M+0` to 1 but the
state never leaves 0, and the network state word stays 0 [L]. Export cabs were
not meant to feed a Live Monitor (or reach Tekken-Net). The relay does not
change the region word: that would turn the cab into a Japanese build, not
link it.

The ISO is TED1B1 "DVD0B"; T55GAME is LZ-compressed on the dongle, so all
addresses come from RAM dumps of the unpacked game.

## Use

1. Boot two PCSX2x6 instances, each with its own data path and PINE slot.
   One with `dongle=NM00026-TED1.ps2`, one with `dongle=NM00026-TEDL.ps2`
   (both `elf=T55LOAD`, `mediasrc=NM00026.iso`, `media=DVD`, HostFs on, the
   dongle's `IOPRP302.246` and friends in the game folder).
2. On the monitor, TOWER OPTIONS > Live relay ON. Leave the cab's Network
   option ON (default). Do not leave the monitor in test mode.
3. `python pine_link.py --t5dr-live <PINE endpoint A> <PINE endpoint B> [more cabs...]`
   (any order, `--seconds N` optional; one TEDL monitor and one or more TED1 cabs,
   see "Several cabs" below). It finds the cab and the monitor from
   their code. Or run `python pine_link.py --t5dr-live` with no endpoints: it
   scans the default PINE slots (28011..28018 on Windows, the matching
   `pcsx2.sock*` names on Linux, or `--slots A,B,...`) read-only until one TED1
   cab and one TEDL monitor are running. Slots with no listener are skipped
   without a connect; other games' slots are closed again at once.
4. Start a 2-player VS game on the cab (P2 challenge works). The monitor
   shows the fight a few seconds behind with a LIVE marker.

Like `--rrv-link`, the automatic hub never selects this: `NMxxxxx` serials
stay reserved for fingerprinted arcade modes. The hub does recognise the three
builds by their code and logs `explicit_link_available` with what to run
(cab, Live Monitor, or "export cab: nothing to link") instead of reporting an
unknown arcade game. Only one PINE client can use a VM at a time, so stop the
hub (or leave those slots out of it) while `--t5dr-live` runs.

### Reconnects and emulator restarts

- Reads that fail on a dropped PINE connection (Windows loopback connections
  time out after 2 s when an emulator stalls) are retried up to three times
  on a fresh connection. Writes are never replayed.
- A gate word the tool set stays on a ledger until it reads 0 again. If a VM
  is unreachable at the end of a session, the tool keeps waiting and restores
  it after the reconnect, and on exit it reports any word it could not confirm.
- Every second the relay checks that both gate words still read 1. If one
  reads 0, the emulator was restarted: the session is dropped and the gates
  are opened again once the game is back. With no endpoints given, slots are
  scanned again, so a VM that comes back on a different slot is found.
- A gate word that already reads 1 when the tool starts, and that this run did
  not set, was left by an earlier run that was killed. The tool says so, uses
  it as found and leaves it at 1 on exit. Restart that VM to clear it.
- The monitor shows the match with a delay. In the live test it was about
  13 seconds of round timer behind the cab at the end of round 2 [L]. The code does
  not hold a deliberate buffer of that size (see "Several cabs"); the relay now
  logs the lag (`max_lag_frames`) so it can be measured.

## How the feed works [S]

One TCP stream to port 10009 (`0x2719`). The cab is the client (default
monitor IP string `192.168.23.9`), the monitor is the server. Each record has
a 0x30-byte header: `+0` type, `+4` total length, `+8..+0xE` shorts, `+0x10`
name, then the payload. Seen: PInfo (1), Char (3), Stage (4), Round (5),
Event (7), Sync (0xA, key frames).

Both sides gate the whole feature on "own IP is in 192.168.23.x":
cab `0x035CFC58`, monitor `0x034FBB18` (set by `0x1B47E8` on the cab). Both
sit above 32 MiB; System 256 has 64 MiB EE RAM.

**Cab (TED1 Ver.B1).** Manager `M = 0x411830`, client `C = 0x476FB0`.
- `0x1D6918` sets `M+0` to 1 at VS-game start (both humans, flags `0x3D9DA0`
  bits 1|2), only with Network ON and mode `0x8C6C04 & 0x7F == 0`.
- `M+0x1C618` state: 0, 1 connect request, 2 waiting for the connected word,
  3/4/5 send PInfo/Stage/Char, 6 rounds and key frames.
- `M+0x1C64C` is a 600-frame watchdog, zeroed only by the receive callback
  `0x1D7850`.
- `C+0x10EC` thread state (2 idle, 3 connecting, 4 connected); `C+0x23E90` the
  connected word set by the connect callback `0x1D77A0`.
- Records go into 4 batches of stride 0x8010 (busy `+0x3E40`, count `+0x3E50`,
  length `+0x3E54`, data `+0x3E58`; fill index `+0x3E30`, done index
  `+0x3E34`). The send-complete callback `0x1D77F8` retires one. Batches go
  out every frame in states 3 to 5 and every 10 frames in state 6.

**Monitor (TEDL Ver.B1).** Manager `L = 0x418000`, server `S = 0x434660`.
- `L+0x1C62C` mode: 0, 1 (wait 300 frames), 2, 3 listening, 4 .. 9 (each
  step gated by data flags `L+0x20..+0x38` that parsed records set), 10 live,
  11 end. `L+0x1C650` watchdog; `L+0x189D4` received key frames, `+4` the
  playback frame. Mode 10 aborts if received < played (`0x1D9B18`).
- Accept callback `0x1DA600`: sets `S+0x49100` handle and `S+0x49108`
  connected, resets the key buffer through `0x1D8B50` (zeroes
  `L+0x189BC..+0x189D4`, 0x3C00 bytes at `L+0x189D8`, `L+0x1C644`) and
  increments `L+0x1C658`.
- Receive callback `0x1DA6B0`: appends to the ring at `S+0x1090` (write, read,
  start 0x8000, end 0x36000, queued; data at `S+0x10B4`), adds to queued,
  zeroes the watchdog and replies with 32 bytes. The main loop
  (`0x1D9528`) parses the ring with `0x1DA840`.

## Several cabs, one monitor

`pine_link.py --t5dr-live` takes any number of TED1 cabs (and exactly one TEDL
monitor): list all the endpoints, or leave them out to scan the slots.
`--pick rotate|first` (default `rotate`) decides between cabs that ask at the
same moment. What the code does, and so what the relay copies:

- **No IP choice [S].** Every cab connects to the fixed string `192.168.23.9`
  (cab `0x8A1428`, stored at client `+0x1110` by `0x1D76F0`), port 10009. The
  monitor never looks at who connected. There is no cab table, no rotation.
- **One session at a time [S].** The monitor's server (`0x1AD180`, listen backlog 2)
  has one receive buffer, one state word and one ring. A connection that arrives
  while one is being served is sent the 8 bytes `REJECTED` and closed (`0x1AD070`
  area, string at `0x86E6A0`). A connection that arrives while the monitor is
  showing something else is refused by the accept callback `0x1DA600` through
  `0x1D9A18` (Live relay option on, not event mode, right tower state).
- **A cab asks only once per match [S].** The battle-start routine (`0x11FB40`)
  arms the manager. State 1 (`0x1D6510`) gives a 30-frame timer and 3 connect
  tries 9 frames apart. A cab that cannot connect in that window gives up for the
  whole match (`0x1D5F38`). It does not retry mid-match, and it does not join
  late.
- So with four cabs the real monitor shows whichever match starts while it is
  free, and the others are simply not shown for that match. The monitor
  alternates between *content* (the tower option list: attract movie, rankings,
  top players, replay broadcast, information, live relay), not between cabs.
- The relay copies this. While a session runs it never connects another cab; the
  waiting cabs' own 30-frame timer ends their attempt, which is what `REJECTED`
  does. When the monitor is free again it picks among the cabs that are waiting
  at that moment. Stats: `refused_busy` counts cabs turned away,
  `max_lag_frames` the largest gap seen between data received and frames played.
- **The lag [S, partly I].** The monitor starts playing after about 20 key frames
  (`0x1D9CC0`, a third of a second) and can never play past what it has received
  (`Cli=%d Svr=%d`, `0x1D9B18`). If it catches up it pauses 120 frames and then
  ends the session (`dataend_time`). The code has no multi-second buffer. A 13 s
  gap therefore comes from the monitor playing slower than the cab produces
  (software renderer, two VMs), or from relay polling, not from a built-in delay
  [I; measure with `max_lag_frames`]. The delay does matter for sharing: after a
  match ends the monitor keeps playing out what it holds, and refuses cabs until it
  is listening again.

## What the relay does

It plays the part of both network stacks, in the order the callbacks would:

1. Check both PINE identities and each role's signatures (8 cab words, 4
   monitor words); one or more TED1 cabs and exactly one TEDL monitor.
2. Set each subnet word from 0 to 1, with readback. Refuse any other value.
3. Close anything a previous run left open.
4. Open a session only when the cab waits (`M+0` 1, state 2, client idle,
   not connected) and the monitor listens (mode 3, accepting, not
   connected): do the accept callback's writes, then set the cab's connected
   word.
5. Each poll, for each busy batch: append its bytes to the monitor ring
   (wrapping at 0x36000), add to queued and zero the monitor watchdog, then
   retire the batch and zero the cab watchdog (what the 32-byte reply does).
   If the ring is nearly full the batch waits.
6. When the cab ends the session (game over), mark the monitor disconnected;
   when the monitor drops it, clear the cab's connected word.
7. Re-check signatures every second. On exit, close the session, wait 0.3 s,
   then put the subnet words back to 0 if they still read 1, else report an
   unconfirmed session.

No code is installed and no instruction is patched.

## Live results [L]

Two PCSX2x6 v0.2.22 VMs on Linux (software renderer, Xvfb), 2026-12-04.

- Prototype run 6: VS Lili vs Dragunov. Cab states 2 to 6; monitor modes
  3 to 4, 6, 8, 9, 10 (mode 10 after the Round record). Fight shown live with
  the LIVE marker, round 1 to round 2 mirrored, one session for the whole
  match (863 batches, 1.45 MB, 2,422 records, no watchdog resets, ring never
  full). At game over the cab closed; the monitor played out its buffer
  (8,600 frames), went to mode 11, then 0, then back to 3 listening by itself.
- Packaged run 7 (`pine_link.py --t5dr-live`, endpoints given monitor
  first): roles found from code, P2 challenge into a VS match, session opened,
  monitor shows the fight with LIVE, the CHAMPION/CHALLENGER labels and the
  WIN count.

Earlier failures that shaped the rules above: without zeroing the cab
watchdog the cab dropped after about 10 s; delivering after the monitor had
disconnected left stale data flags and the monitor aborted; opening a session
while the monitor was in mode 0/1 did the same.

## Limitations

- Qualified only for cab TED1 Ver.B1 (JPN) and monitor TEDL Ver.B1. TED2
  (EXP1) is recognised as a cab but never opens a session (see above).
- Several cabs are supported, one at a time; see "Several cabs" (the real monitor
  does not pick by IP either, so there is nothing more to model).
- The relay must be the only PINE client on both VMs while it runs.
- The display lags a few seconds behind the cab, as on real hardware the
  monitor plays from a buffer [I: the length of the lag on hardware].
- Tekken-Net and ALL.Net need servers and are not attempted.

[Multi-cab arbitration and playback analysis](multi-cab-analysis.md)
