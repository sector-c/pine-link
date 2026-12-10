# PS2 Time Crisis II and Time Crisis 3: native i.LINK link (experimental)

Retail discs: Time Crisis II USA (SLUS-20219) and Time Crisis 3 USA
(SLUS-20645). Code: `research/tchome/`. No `.protocol` file is read.

## Use

1. Start PiNE.LINK (`START_NATIVE.cmd`; Linux: `python -m research.native_attach`)
   and the two emulators in any order, PINE on 28011 (player 1) and 28012
   (player 2), the same game on both. PiNE.LINK can be started before the
   games boot or later, while they are at the title screen or in the menus.
2. Go to Arcade > LINK on both. LINK stays greyed until the other console is
   heard, and lights within a second or two of both being hooked. TC2: pick
   Story Mode on both. TC3: pick Story Mode on player 1.

Messages per port: `GAME BOOTING, WAITING FOR TIME CRISIS II` (or `3`),
`PINE.LINK CONNECTED (PLAYER n, TC2 USA)`, then `LINK RUNNING. CTRL+C TO
STOP.` once both are hooked. `PINE.LINK CONNECT FAILED. HARD RESET GAME TO
TRY AGAIN. (CODE n)`: 1 = the game was already in a linked game (the other
console had been heard, which only another link can cause), 2 = the code did
not verify or the game did not run a frame within 3 s of a late hook (paused
or stalled), 3 = the shim region at 0x000C0000 was not free. A reset or closed
game is hooked again when it boots; switching both emulators from TC2 to TC3
needs no PiNE.LINK restart. Dedicated watcher for debugging:
`python -m research.tchome.tchome_attach tc2|tc3ps2`.

## How it works

Both games link through Namco's nmILsock wrapper over Sony's ILSOCK IOP
server, the same wrapper as arcade TC3 (`docs/games/time-crisis/tc3-native-ilink.md`):
nine `sceSifCallRpc` sites, RPC IDs 0x76550724..0x76550741, same order and
buffer layouts. The boot code calls the link init once at the end of startup
(TC2 0x215190, TC3 0x2388D0): nmILsockInit, local address, three sockets,
then the receive thread, the only caller of recv/recvfrom. Each frame the main
loop asks for the node (reply word & 0x3F) and sends one batch. Terminate and
the other wrapper entries have no callers.

PiNE.LINK recognises each disc by its nine call words and a hash of the
library span (TC2 0x2AA4F8-0x2AB458, TC3 0x1D0440-0x1D1150). While
nmILsockInit's "initialized" word (TC2 gp-0x2238 = 0x482038, TC3 gp-0x6FEC =
0x43B104) is still zero, it writes the shim region, reads it back and points
the nine calls at the shim, checking that word before and after each step.
The shim returns the port index as the node, so the relay's node getter patch
is not needed, and uses the no-alarm wake mode.

### Hooking at the title screen or menus

On stock PCSX2 the IOP never completes an i.LINK receive. Once a game has run
its link setup, its three sockets exist on the IOP and its receive thread
(TC2 0x214D70, TC3 0x238400) sleeps inside a blocking recvfrom RPC that never
returns; that is why LINK stays greyed. Pointing the calls at the shim alone
cannot wake that thread, so a late hook restarts it (`install_late`,
`research/tchome/late_restart.S`):

1. Check that the receive thread exists (id word TC2 gp-0x27D0 = 0x481AA0,
   TC3 gp-0x6CD0 = 0x43B420) and has not heard a peer (connected flag TC2
   gp-0x1B30 = 0x482740, TC3 gp-0x6D00 = 0x43B3F0; set means code 1).
2. Write the shim region as at boot plus a 204-byte stub after the receive
   ring (+0x5600, data at +0x5700) and read it back.
3. Point eight calls at the shim and the per-frame node call (TC2 0x2AB424,
   TC3 0x1D1118, main loop only) at the stub.
4. On the game's next frame the stub, once: TerminateThread and DeleteThread
   on the sleeping receive thread; the game's own socket setup (TC2 0x214FE8,
   TC3 0x2386C0: three sockets, bind 0x3412, broadcast connect), now answered
   by the shim; the game's own receive thread start (TC2 0x214F38, TC3
   0x238630). It then marks itself done and continues into the shim as the
   node call.
5. PiNE.LINK sees the done mark (within 3 s), points the node call at the shim
   too and checks the call sites; the shim then serves the game exactly as if
   it had been hooked at boot.

The pending IOP request and its client are left alone: no later call goes to
the IOP. Before the link setup has run (boot), the original boot-time hook is
used unchanged.

## What ran

Linux, stock PCSX2 2.9.129, SCPH-39001, software renderer:

- Boot hook, PiNE.LINK started first, one run:
  - TC2 USA pair: both hooked during boot; relaunching both emulators
    reconnected them; Arcade menu LINK lit with readiness 3 on both; LINK menu
    with opposite sides (1P right/Robert, 2P left/Keith); linked Story to
    STAGE 1. 9,465 / 9,528 datagrams each way, 0 dropped.
  - TC3 USA pair, same PiNE.LINK run: both hooked during boot; Arcade LINK
    lit; LINK menu; Story Mode on player 1 started the stage on both. 7,968 /
    7,905 datagrams, 0 dropped.
- Late hook, both games booted to the Arcade menu with LINK greyed, then
  PiNE.LINK started (`research.native_attach`):
  - TC2 USA: both hooked within a second, link state 3, LINK lit; LINK menu
    with opposite sides (left Keith, right Robert); Story Mode on both reached
    STAGE 1 and the opening cutscene on both. 60 s: 8,965 / 8,874 datagrams,
    0 dropped.
  - TC3 USA: both hooked, LINK lit on both; LINK menu; Story Mode on player 1
    started the stage intro on both. 30 s: 4,932 / 4,926 datagrams, 0
    dropped.

Not run: Windows, combat, long sessions, frame-rate measurement, JP TC3
(SLPS-25290 is not pinned; it needs its own disc ELF).

## Tests

`research/tchome/test_tchome_native.py`: tables, attach through the dedicated
and shared watchers on model memory, the late hook through both watchers
(the stub's restart modelled), waiting for the receive thread during link
setup, refusal of an already linked game with no writes, a stalled game
(code 2), the stub itself in Unicorn (stops the thread, runs both game
functions once, keeps the node call's arguments, then only the shim), the
stub hex against its source (clang), TC2/TC3 not mixed, launcher. `TCHOME_ELFS=<folder with
SLUS_202.19 and SLUS_206.45>` re-derives the pins, init words and late-hook
addresses from the disc ELFs.
