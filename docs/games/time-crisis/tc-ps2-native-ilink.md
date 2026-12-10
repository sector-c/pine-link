# PS2 Time Crisis II and Time Crisis 3: native i.LINK link (experimental)

Retail discs: Time Crisis II USA (SLUS-20219) and Time Crisis 3 USA
(SLUS-20645). Code: `research/tchome/`. No `.protocol` file is read.

## Use

1. Run `START_NATIVE.cmd` first (Linux: `python -m research.native_attach`).
2. Start both emulators and the game the way you normally do, PINE on 28011
   (player 1) and 28012 (player 2), the same game on both.
3. Go to Arcade > LINK on both. TC2: pick Story Mode on both. TC3: pick Story
   Mode on player 1.

Messages per port: `GAME BOOTING, WAITING FOR TIME CRISIS II` (or `3`),
`PINE.LINK CONNECTED (PLAYER n, TC2 USA)`, then `LINK RUNNING. CTRL+C TO
STOP.` once both are hooked. `PINE.LINK CONNECT FAILED. HARD RESET GAME TO
TRY AGAIN. (CODE n)`: 1 = the game had already started its i.LINK setup
(PiNE.LINK was started after the game finished booting), 2 = the code did
not verify, 3 = the shim region at 0x000C0000 was not free. A reset or closed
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

## What ran

Linux, stock PCSX2 2.9.129, SCPH-39001, software renderer, PiNE.LINK started
first, one run:

- TC2 USA pair: both hooked during boot; relaunching both emulators
  reconnected them; Arcade menu LINK lit with readiness 3 on both; LINK menu
  with opposite sides (1P right/Robert, 2P left/Keith); linked Story to
  STAGE 1. 9,465 / 9,528 datagrams each way, 0 dropped.
- TC3 USA pair, same PiNE.LINK run: both hooked during boot; Arcade LINK
  lit; LINK menu; Story Mode on player 1 started the stage on both. 7,968 /
  7,905 datagrams, 0 dropped.

Not run: Windows, combat, long sessions, frame-rate measurement, JP TC3
(SLPS-25290 is not pinned; it needs its own disc ELF).

## Tests

`research/tchome/test_tchome_native.py`: tables, attach through the dedicated
and shared watchers on model memory, late-start refusal with no writes and the
HARD RESET wording, TC2/TC3 not mixed, launcher. `TCHOME_ELFS=<folder with
SLUS_202.19 and SLUS_206.45>` re-derives the pins and init words from the
disc ELFs.
