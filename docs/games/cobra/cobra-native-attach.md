# Cobra native link: start PiNE.LINK first (attach flow)

2026-12-10. Experimental. `START_NATIVE.cmd` in the repository root.

## Use

1. Run `START_NATIVE.cmd`. It prints `PINE.LINK READY`.
2. Start both emulators and Cobra the way you normally do (no paused start,
   no special INI). Player 1's cabinet must be on PINE port 28011 and player
   2's on 28012; `START_NATIVE.cmd --slots A B` changes that (player 1 first). On Linux,
   run `python -m research.native_attach --slots PATH_A PATH_B` with the two
   emulator Unix PINE sockets; the Linux backend cannot identify TCP peers.
   Close other PINE clients first and use the same Cobra revision in both cabinets.
3. Each port prints `COBRA BOOTING`, then `PINE.LINK CONNECTED (PLAYER n, ...)`.
   The first cabinet up runs on its own until the other one boots, then
   `LINK RUNNING` and the games link by themselves.

PiNE.LINK hooks each game in the moment between the game loading its code and
starting its networking (about 18 s at full speed), with no pause and no key
presses. If it reaches a game too late, the port prints
`PINE.LINK CONNECT FAILED. CLOSE AND RESTART GAME TO TRY AGAIN. (CODE n)` (codes in
[attach messages](../../hub/attach-messages.md)) and hooks the game when it
boots again. If a game is closed while linked, the link stops and asks for
both games to be restarted.

**Restart means close the game and start it again.** In PCSX2x6 v0.2.22,
System > Reset leaves Cobra on a black screen even without PiNE.LINK.

Card readers and printing are not in this mode yet; use
`beta-tests/TEST_COBRA_NATIVE*.cmd` for those. TC4 is not in this mode yet.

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
