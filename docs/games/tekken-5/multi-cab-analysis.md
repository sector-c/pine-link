# Tekken 5 DR Live Monitor: how it picks cabs, the lag, and everything else it does

2026-12-04. Static analysis of the unpacked game code (TED1 Ver.B1 cab, TEDL Ver.B1
monitor, EE RAM dumps taken once at attract mode, no match played). No live
multi-cab test was run, to save tokens; the new logic is covered by offline tests.

Labels: **[S]** static (read from code or strings), **[L]** seen live earlier,
**[I]** inferred, **[?]** unknown.

## 1. Short answers

1. **The monitor does not choose between cabs, and it does not rotate between
   cabs.** It serves one cab for a whole match, first come first served. A second
   cab that connects meanwhile gets the 8 bytes `REJECTED` and is dropped. What the
   monitor alternates between is *content* (attract movie, rankings, top players,
   replays, information, live relay). [S]
2. **The ~13 s lag is not a deliberate buffer for switching.** The code starts
   playback after about 20 key frames (a third of a second), never plays past what
   it has received, and pauses and then ends the session if it catches up. The
   gap seen in the test most likely comes from the monitor VM playing slower than
   the cab VM (software renderer) or from relay polling. [S for the code, I for
   the cause.] The relay now logs the gap so it can be measured.
3. **Several cabs now work in the relay** (patch below), copying the real
   behaviour: one session at a time, others turned away for that match.
4. Everything the monitor shows except the live relay is **content from the
   Tekken-Net servers** (or a local movie). None of it works under emulation yet.

## 2. How the monitor handles several cabs [S]

| Fact | Where |
|---|---|
| Every cab connects to one fixed address, the string `192.168.23.9`, port 10009 | cab string `0x8A1428`, stored at client `+0x1110` by `0x1D76F0`; connect in `0x1D78A0` |
| The same string is also in the cab's network test (`0x13D818`) and in the monitor's debug screens | `0x87FBB8`, `0x84EC30`, `0x871118` |
| The monitor never looks at the peer address. Its accept callback takes only the socket and the port | `0x1DA600` |
| The monitor has one server context: one socket, one state word, one receive buffer, one ring, one `connected` flag | `0x1AD180` (init), server struct `0x434660` (`+0x1090` ring, `+0x49100/08` handle and connected) |
| Listen backlog is 2. While a session runs, any further accepted connection is sent `REJECTED` and closed | `0x1AD00C` (`listen(fd,2)`), `0x1AD070` to `0x1AD0A0`, string at `0x86E6A0` |
| When no session runs, the accept callback still refuses unless the monitor is in a state that allows live: Live relay option on, not event mode, tower scene idle or live | `0x1DA600` calls `0x1D7F38`, which calls `0x1D9A18` |
| A cab asks once per match, at battle start | battle-start routine `0x11FB40` calls `0x1D6918`, which sets manager `+0` to 1 |
| The ask lasts 30 frames with 3 connect tries 9 frames apart. If it fails the cab gives up for the whole match. It never retries mid-match and cannot join late | `0x1D6510` (timer 30, tries 3, back-off 9), `0x1D6578`, give-up `0x1D5F38` |
| Cab records carry no cab id. The parser reads only the record type and length from the 0x30 header, and every queue is a single stream (256 entries) | `0x1DA840` and its handlers `0x1D7928..0x1D8C90` |

So with four cabs on a real LAN, the monitor shows the first match that starts
while it is free. Cabs that start while it is busy are not shown for that match.
After a match the monitor keeps playing out what it holds and only then listens
again, so the cabs are refused during that tail too. A cab will not try again
until its next match. [S]

The full set from the press photo (4 cabs plus a monitor) fits this: the cabs
cannot see each other, and the monitor is the only shared screen.

## 3. The delay [S, with an inference]

- Key frames arrive as record type 10 (`Key(%d)`), one entry per game frame.
  The monitor stores the number of the newest one at manager `+0x189D4` and counts
  its own playback at `+0x4`.
- Before playback it waits for `0x14 - received` ticks, 20 at most (`0x1D9CC0`,
  `0x1D9CF0`). That is about 0.33 s at 60 Hz.
- Playback must stay at or behind the data: if received is less than played, it
  aborts and prints `Cli=%d Svr=%d` (`0x1D9B18`).
- If playback catches up with the data (and the stream is still open) it pauses 120
  frames with a wait message, then ends with `dataend_time` (`0x1D9B18`).
- There is no code path that holds a multi-second reserve.

So a baked-in 13 s buffer does not exist in this build. The gap seen live
[L, 13 s of round timer at the end of round 2] is a *lag that grows*: the monitor
consumes at its own game speed, so any speed difference between the two VMs piles
up. Two software-rendered VMs at 40 to 50 % speed make that likely [I]. Relay
polling and the cab's 10-frame send cadence in a round add only fractions of a
second [I].

To settle it, the relay logs `max_lag_frames` (received minus played, from the two
words above) in its stats line. A flat value points at buffering, a value that
grows with match time points at speed. Reading those two words needs no extra
test run: it comes with the next normal live match.

## 4. What the monitor does besides live relay

The tower option list (TEDL strings `0x873638..0x873790`, table `0x77D980`, one ON/OFF
byte each, read through `0x131240`) is the content carousel. Thirteen items: [S]

| # | Item | Source | Works under emulation now |
|---|---|---|---|
| 0 | Attract movie | local, from the disc [I] | probably yes; it plays in attract today [L] |
| 1 | Monthly playspot ranking | Tekken-Net server (`tk5-load-ranking-tbl`, `rank-data`) [S names, I source] | no |
| 2 | Total playspot ranking | same | no |
| 3 | Monthly area ranking | same | no |
| 4 | Total area ranking | same | no |
| 5 | Monthly national ranking | same | no |
| 6 | Total national ranking | same | no |
| 7 | Playspot top player information | server (profile fields `name_point`, `comment_point`, `face`, `syogo`, `danni`, match history `taisen_rireki`) [S names, I source] | no |
| 8 | Area top player information | same | no |
| 9 | **Live relay** | **LAN, from the cabs** (TCP 10009) [S, L] | **yes**, via `--t5dr-live` |
| 10 | Replay broadcast | server (`tk5-load-replay-tbl`, `replay-id-list`, `replay-id`, `replay-blk-idx`, `replay-data`), played by the same record parser as live (scene 10 with manager `+0` = 1; live is 2) [S names, I source] | no |
| 11 | Playspot information | server notice for the shop, drawn by `play_spot_info_*` [S names, I source] | no |
| 12 | Official information | server notice, nationwide (matches the press text) [I] | no |
| 13 | Event mode | local mode switch; the accept gate refuses a feed while it is on [S gate, ? purpose] | n/a |

Server endpoints in the monitor: `tk55rpc.is.rd-namco.com` (release),
`tk55rpc-test...` (testing), `tksv1.qb.rd-namco.com`, `rdcom38-4.rd.namco.co.jp`,
all HTTP or HTTPS RPC, plus `naominet.jp/sys/servlet/PowerOn` (ALL.Net) [S]. The cab
uses the same RPC set for the other direction: `tk5-query-save-replay`,
`tk5-pre-save-own-replay`, `tk5-save-own-replay` upload a cab's replay, which is
how replays reach the monitor [S names, I flow].

Also in the monitor, not for the public: debug overlays (`Rank:`, `Telop:`,
`Spot:`, `Maker:`, `Replay:`, `ReplayID:`, `Cli=/Svr=`), a profanity filter for
names (`0x871898...`), and a cab-style TOWER OPTIONS menu with coin and credit
settings (Start cost, Continue cost, coin chutes, credit mode, free play, speaker,
resolution, network) [S].

What the monitor does offline [?]: with the servers unreachable the content items
have nothing to draw. Only the attract movie and live relay can run. We have seen
attract and live. We have not seen how it behaves with a ranking item switched on
and no server, so it is safest to leave items 1 to 8 and 10 to 12 off in TOWER
OPTIONS for now.

## 5. The patch

`0002-t5dr-live-multi-cab.patch` (on top of `main25/0001-t5dr-live-relay-link.patch`;
`git am` applies cleanly to a tree with 0001).

```
python pine_link.py --t5dr-live CAB1 CAB2 CAB3 MONITOR      # explicit, any order
python pine_link.py --t5dr-live                              # scan slots: one or more cabs, one monitor
python pine_link.py --t5dr-live ... --pick first|rotate      # default rotate
```

- One monitor, one or more TED1 cabs. Export cabs (TED2) are skipped with a note.
  With exactly two endpoints nothing changes from 0001.
- One session at a time. While it runs no other cab is connected. A waiting cab's
  own 30-frame timer ends its attempt, which equals the real `REJECTED`. `refused_busy`
  counts those.
- When the monitor is free again and several cabs are waiting, `rotate` serves the
  one served longest ago (fair), `first` always takes scan order.
- Gates for every cab and the monitor are opened and restored through the same
  ledger as before.
- Stats gain `refused_busy` and `max_lag_frames`.
- Tests: 10 new (3 cabs, arbitration, rotate fairness, nothing written to refused
  cabs, only the serving cab's batches delivered, gate restore for all VMs,
  export cab skipped, scan with several cabs, lag reading). Full suite: 1001 OK,
  17 skipped.
- Docs: new section "Several cabs, one monitor" in
  `docs/games/tekken-5/t5dr-live-relay.md`, README row.

**Not tested live.** The two-VM path is the one proven in main25. The multi-cab
code reuses that path for the serving cab and writes nothing to the others, so the
live risk is small, but a three-cab run has not happened. If you want it: start
three TED1 cabs and one TEDL on distinct PINE slots, run the command above, start
a VS match on each cab in turn and watch `refused_busy`.

One thing to know before testing: a cab only asks during the first half second of
a match, and the relay polls every 5 ms, so a cab started while the monitor is
busy will be shown nothing for that match. That is the intended behaviour.
