# Native link: start PiNE.LINK first (attach flow) — Cobra, TC3, TC4 and RRV

2026-12-10. Experimental. `Start.cmd` in the repository root.

## Use

1. Run `Start.cmd`. It prints `PINE.LINK READY`.
2. Start both emulators and the same supported game the way you normally do (no paused start,
   no special INI). Player 1's cabinet must be on PINE port 28011 and player
   2's on 28012; `Start.cmd --slots A B` changes that (player 1 first). On Linux,
   run `python -m research.native_attach --slots PATH_A PATH_B` with the two
   emulator Unix PINE sockets; the Linux backend cannot identify TCP peers.
   Time Crisis 3: tick "Link as 2P" on player 2's emulator ([TC3 native](../time-crisis/tc3-native-ilink.md)).
   Close other PINE clients first and use the same game (and Cobra revision) in both cabinets.
3. Each port prints `COBRA BOOTING`, then `PINE.LINK CONNECTED (PLAYER n, ...)`.
   The first cabinet up runs on its own until the other one boots, then
   `LINK RUNNING` and the games link by themselves.

PiNE.LINK hooks each game in the moment between the game loading its code and
starting its networking (about 18 s for Cobra at full speed), with no pause and no key
presses. If it reaches a game too late, the port prints
`PINE.LINK CONNECT FAILED. CLOSE AND RESTART GAME TO TRY AGAIN. (CODE n)` (codes in
[attach messages](../../hub/attach-messages.md)) and hooks the game when it
boots again. If a game is closed while linked, the link stops and asks for
both games to be restarted.

**Restart means close the game and start it again.** In PCSX2x6 v0.2.22,
System > Reset leaves Cobra on a black screen even without PiNE.LINK.

## Cobra card readers and printing

Disabled by default: PCSX2x6 v0.3.0+ handles cards and printing itself.
Use `Start.cmd --readers` to opt into legacy PiNE.READER on older builds,
or after disabling the emulator's reader on v0.3.0+. With that opt-in, each cabinet starts
its own C1231LR model when its native hook is installed, without waiting for
the other cabinet or opening another PINE connection. A separate `reader_handshake`
event for each slot confirms the original UART initialization, not a completed
card transaction. Fresh handshake, code, cursor and process checks still apply.
A failed reader stops the link; close and restart both games before retrying.

Use the usual saved card inventory (`reader/games/cobra.ex/cards` or
`reader/games/cobra.jp/cards`). Back up saved cards before testing: the models
can write them and capture print artwork. In a separate command window, use
`python -m hub.card_gui --revision ex --slots 1 2` (replace `ex` with `jp` for JP).
Optional `--reader-card SLOT:blank` or `SLOT:card.bin.N`, `--reader-state-dir`,
and `--reader-font-source` match the dedicated launcher. Use the same state
directory for the card selector. `Start.cmd` runs link only; `--no-readers` remains accepted.
Reader selection and font options require `--readers`. The dedicated paused-start beta launchers remain available.

This running-attach reader integration is tested offline only; the original
UART startup window, sustained gameplay performance and game-driven card
read/write/print/eject still need live qualification on both revisions.

## Time Crisis 4

Same flow. Set cabinet 1 as player 1 and cabinet 2 as player 2 (JVS
`LightgunLinkAs2P=false` and `true`, respectively); the automatic attach
launcher does not edit the emulator settings. TC4 loads its code about 0.2 s after boot and starts networking at
about 8 s in the supplied Linux tests. The check is on the code in memory, so
setups whose .acgame boots the System 246 loader (`elf=boot.elf`, which reads
TC4LOAD from the hard-drive image) are covered by this approach; the dedicated
`TEST_TC4_NATIVE.cmd` needs the TC4LOAD file. Automatic TC4 attach uses the
non-blocking build and answers empty receives after a 1 s hold unless an explicit
receive timeout is configured. Reported Linux results: both started together,
linked at 60 FPS; cabinet 2 started a minute later, cabinet 1 ran attract alone
at 60 FPS and the pair linked when cabinet 2 booted. These results predate the
integration safeguards (rechecking the cold window and carrying socket epochs
across a late join). Windows and live qualification of those safeguards are pending.

## Ridge Racer V Arcade Battle

The same `Start.cmd` also discovers and serves RRV, using its pinned
code signatures and existing native router. Use matching revisions and
distinct PCB IDs. One RRV cabinet can reconnect while the other runs; when
both leave, the watcher resumes discovery. The dedicated
`python -m research.rrv.rrv_attach` remains available for diagnostics. See [RRV native i.LINK](../ridge-racer-v/rrv-native-ilink.md)
for setup, limitations and the supplied Linux evidence. Shared-launcher
RRV integration is tested offline, not yet live.

## Linux evidence (2 × PCSX2x6 v0.2.22, software renderer, Cobra EX)

| Case | Result |
|---|---|
| PiNE.LINK first, both emulators started together | both hooked during boot; linked (mode 3, good 32) from 20 s; 60 FPS both; 260 s without a drop |
| Emulators first, PiNE.LINK 45 s later | `CODE 1` on both, nothing written; after a restart both hooked and linked |
| Both emulators closed while linked, then started again | link stopped; both re-hooked on boot and linked |
| Cabinet 2 started 30 s after cabinet 1 | linked about 30 s after cabinet 2 started; stayed linked |
| Cabinet 2 started 2 min after cabinet 1 | cabinet 1 ran attract alone at 60 FPS; linked when cabinet 2 booted; stayed linked 130 s. In one of two tries cabinet 2's emulator crashed in its recompiler a second after linking; the repeat was clean |

Before cabinets were served as soon as they were hooked, a cabinet that booted
well before the other froze on a white screen until the other arrived.

## How it works

`research/native_attach.py` polls each PINE port. When Cobra's code is in
memory (EX or JP signatures), unmodified, and its network state is still all
zero, `Peer.install_running()` writes the ring region and the non-blocking
image, then checks the code, anchors and network state again. Serving starts
with the first hooked cabinet; the other joins the same serve loop when it is
hooked. Tests: `research/test_native_attach.py`.

Installation into an executing VM is not atomic. If a guard fails, close and
restart the game rather than retrying the uncertain boot. Windows live
qualification is pending.
