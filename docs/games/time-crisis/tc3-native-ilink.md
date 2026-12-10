# Time Crisis 3 arcade: native i.LINK link (non-blocking)

2026-12-10. Experimental. Shared automatic launcher with Cobra, TC4 and RRV; dedicated TC3 launcher added. Replaces the `--tc3-link` relay for players (the relay stays for now).

## How to run it (Windows or Linux)

1. Run `START_NATIVE.cmd` first (or the dedicated `START_TC3_NATIVE.cmd`; Linux: `python -m research.native_attach --slots PATH_A PATH_B` with the two Unix PINE sockets, or `python -m research.tc3.tc3_attach`). Close other PINE clients first.
2. Start both emulators and Time Crisis 3 the way you normally do: any folder layout, `elf=boot.elf` or `elf=TC3LOAD`, PINE on 28011 (player 1's cabinet) and 28012 (player 2's). Other ports: `--slots 28011 28012`.
3. Player 2's emulator: Controller Settings > JVS Controls > Cabinet settings > tick **Link as 2P (right side)**; player 1's unticked. LINK AS is the cabinet's I/O switch, which PiNE.LINK cannot set. If a cabinet reports the wrong side, PiNE.LINK says so once (`PORT n: THIS CABINET IS LINK AS 1, PLAYER 2 NEEDS LINK AS 2. TICK "LINK AS 2P" ...`). TEST MODE > OTHERS > CABINET must be LINKED (the factory default); SINGLE is reported the same way.
4. Both cabinets must run the same region (JP+JP, EX+EX or US+US): the game itself refuses to link across regions.

PiNE.LINK reads no game files. It recognises TC3 by its own code in memory: the nine nmILsock call sites and a hash of the library (JP 0x2073C0-0x208080, EX +0x2C0, US +0x220) for each region. TC3 loads its code about 10 s before it starts its link (measured live on EX at full speed); in that window PiNE.LINK writes the shim region at 0x000C0000, reads it back, then points the nine calls at the shim. nmILsockInit's "initialized" word (gp-0x7458) is zero until the first library call has returned, before any socket exists; it is checked before and after each step, so a hook lands before the game's first socket call or is refused. A stale non-zero word while the code is still loading gets the same 2 s grace as the code itself.

Messages, per port: `WAITING FOR EMULATOR`, `EMULATOR FOUND, WAITING FOR GAME`, `GAME BOOTING, WAITING FOR TIME CRISIS 3` (dedicated launcher), `PINE.LINK CONNECTED (PLAYER n, TC3 EX)`, then `LINK RUNNING. CTRL+C TO STOP.` once both are hooked. Each game runs on its own as soon as it is hooked. `PINE.LINK CONNECT FAILED. CLOSE AND RESTART GAME TO TRY AGAIN. (CODE n)`: 1 = the game had already started its link (PiNE.LINK was started too late), 2 = the code did not verify, 3 = the shim region or its margins were not empty. A game that is reset or closed prints `GAME RESET OR CLOSED. IT RECONNECTS WHEN IT BOOTS AGAIN.`; restarting PiNE.LINK while both games run picks the hooked games back up. After updating from an older RRV shim, close and cold-boot both emulators before attaching; the updated watcher refuses an older shim. Re-adoption verifies the shim code, wake mode, handler and RPC table. Logs: `~/PiNE.LINK-native-runs/<id>/events.jsonl` (a `tc3_settings` row records each cabinet's LINK AS and CABINET).

## What it is

TC3 links over i.LINK through Namco's nmILsock wrapper around Sony's IOP ILSOCK server, one `sceSifCallRpc` per socket call (RPC IDs 0x76550724-0x76550741). On stock PCSX2x6 the IOP never delivers a datagram. The RRV shim (`research/rrv/ilsock_shim.S`) and router answer those calls inside the game; the host only moves datagrams between the cabinets' rings over PINE. No game memory besides the nine call words and the shim region is written, and nothing in the game waits for the host.

| RPC | nmILsock call | Shim operation |
|---|---|---|
| 0x724 | init | OK0 |
| 0x728 | socket | SOCKET |
| 0x72A / 0x72B | bind / connect | BIND / CONNECT |
| 0x72E / 0x72F | recv / recvfrom (receive thread only) | RECV / RECVFROM |
| 0x730 | batched send, no-wait: `count` datagrams of one length, on a connected socket | **SENDN** (new, op 11) |
| 0x740 | local address | ADDR |
| 0x741 | node info, no-wait, every frame | NODE |

How TC3 uses its sockets: socket 0 bound to port 0x3412 receives; socket 2 is connected to the broadcast address and carries the frame's three 492-byte records until a peer is known; the receive thread connects socket 1 to the first address whose first record arrives, and the frame's records go there from then on. The host labels every datagram with a per-cabinet address, so both cabinets can report the same local address. The node word is the cabinet's index, so player 1's cabinet is i.LINK node 0 and player 2's node 1: the relay's node-getter patch is not needed.

Two shim changes, shared with RRV:

- **SENDN** for 0x730 (after the alarm handler; the new wake-mode dispatch shifts the handler address, which is staged with the matching shim). The game reads the call's result at +4 of the reply on the next frame and wants the length.
- **Wake mode** (region +0x48). RRV keeps mode 0: a BIOS alarm every 8 hblanks wakes a waiting receiver. TC3 patches the kernel's alarm code at boot and stalled right after creating its sockets when the shim armed BIOS alarms (live, both cabinets, every time). Mode 1 arms no alarms: any socket call other than a receive (TC3 makes two from its main thread every frame) signals the receiver's semaphore once a datagram is waiting. Only the game's own receive thread ever sleeps.

## Live results (Linux, 2 x PCSX2x6 v0.2.22, software renderer, 4-core host)

TC3 EX on both, `elf=TC3LOAD`, watcher first, then both emulators:

- Both hooked during boot; link state 3 (LINK : ON) in attract within seconds; SELECT GAME MODE shows LINK PLAY mirrored; LINK PLAY on both > COOPERATE WITH YOUR PARTNER > tutorial > STAGE 1 > stage intro > AREA 1 ACTION, partner tagged 1P on the other screen; both players out of cover and firing at the same enemy squad from their two sides, area timers within 0.05 s of each other (22.81 / 22.86). 0 shim faults.
- 10 minutes: 78,099 / 76,860 datagrams each way, 0 dropped by the shim or host while both ran at full speed. In AREA 1 the software renderer runs the cabinets at about 25-45% speed, unevenly; when player 2's cabinet ran far slower the host dropped 85 datagrams for it (its receive ring was full); the link stayed at state 3. FPS = VPS on both throughout, so the games never waited for the link.
- Restarting the watcher with both games running re-adopted both hooks and the link came back to state 3.
- Wrong-side hint verified offline only (the live pair was set up correctly; the reader returned LINK AS 1 / 2 and LINKED / LINKED).

Not yet run: Windows; `elf=boot.elf` (the only boot.elf here is Cobra's, which does not boot TC3; recognition is by the loaded code, so it should not matter); JP and US live (same code, own pinned hashes, all three re-derived from the original TC3LOADs); play past AREA 1; a full-speed check on a faster host.

## Tests

`research/tc3/test_tc3_native.py`: SENDN in Unicorn (three records to the connected peer, reply +4, full ring, bad batches), wake mode 1 (no alarm, signal only when a datagram waits, never from a receive, alarm mode unchanged), node word, revision and region tables, the dedicated and shared watchers on model memory (hook during boot, loader without a game ID, too late = code 1 with no writes, stale init word grace, TC3 and RRV never mixed, LINK AS / CABINET hints), and the Windows launchers. Set `TC3_ELFS` to a folder with the original TC3LOAD files to re-derive the pinned call sites and library hashes.
