# Silent Scope 2: Dark Silhouette: native i.LINK link (experimental)

Retail disc: Silent Scope 2: Dark Silhouette USA (SLUS-20243 / CRC 6689682D).
Code: `research/ss2/`. No `.protocol` file is read. This replaces the relay
(`ee-ss2-ring-relay-v1`, [testing guide](ss2-experimental-testing.md)) for this
disc when `START_NATIVE.cmd` is used; do not run both on the same emulators.

## Use

1. Run `START_NATIVE.cmd` first (Linux: `python -m research.native_attach`;
   SS2 only: `python -m research.ss2.ss2_attach`).
2. Start both emulators and the game the way you normally do, PINE on 28011
   (console 1) and 28012 (console 2).
3. On one console set Options > System Settings > Link ID to Player2 (both
   default to Player1, and the game refuses linked play with the same ID).
   The setting is the game's own and is saved with its options.
4. The title screen shows `LINKED PLAY AVAILABLE` on both. Pick Linked Play
   on both, then shoot the same mode (Story or a Duel) on both.

Messages per port: `GAME BOOTING, WAITING FOR SILENT SCOPE 2`,
`PINE.LINK CONNECTED (PLAYER n, SS2 USA)`, then `LINK RUNNING. CTRL+C TO STOP.`
once both are hooked.

The hook goes in between the game loading its code and starting its i.LINK
setup, about 6 s into boot (before the Konami logo), so start PiNE.LINK
first. If it finds a game that is already past that point it prints
`PORT n: PINE.LINK CONNECT FAILED. HARD RESET GAME TO TRY AGAIN. (CODE 1)`:
PCSX2 System > Reset (or restarting the game) is hooked again as it boots.
Code 2: the game's link code did not verify; code 3: the shim region at
0x000C0000 was not free. Restarting PiNE.LINK picks up consoles it hooked
earlier, and the title goes back to `LINKED PLAY AVAILABLE`.

## How it works

SS2 links through Sony's EE i.LINK socket library (libilsock 2.1, `socketee.c`)
and the ILSOCK IOP module it loads from the disc. It is the same library and
the same RPC IDs (0x80000B84..0x80000BC1) and buffer layouts as Ridge Racer V,
so SS2 shares the RRV shim (`research/rrv/ilsock_shim.S`) and host router; the
only SS2 code is its revision pin (`research/ss2/ss2_native.py`).

What the game does (USA addresses, gp 0x24D5F0):

- main (0x119570) runs link init 0x196F10: loads ILINK.IRX and ILSOCK.IRX,
  sceILsockInit (RPC 0xB84, then its init word 0x2469BC = 1) and the local
  address (0xBC0); then 0x196FF0 opens three sockets (0xB88, 0xB8A): socket 0
  on port 0x3412 for receiving, socket 2 connected (0xB8B) to the broadcast
  address, and starts the receive thread 0x1971F0 (entry stored at 0x3AD884).
- the frame sender 0x197510 splits each 744-byte message into two 492-byte
  records and sends them (0xB8C).
- the receive thread does recvfrom (0xB8F) until a record comes from another
  address, connects to it and sets 0x246990 = 1, then recv (0xB8E) into the
  game's 16-entry ring 0x3AD8B0. The game reads only the newest complete
  message in that ring.
- 0x1971B0 closes the sockets (0xB89) and 0x196FF0 reopens them: the game's
  own link reset.

PiNE.LINK points the nine `jal sceSifCallRpc` sites of the library at the shim
(0x197BB4, 0x197C50, 0x197CC0, 0x197D54, 0x197DF4, 0x197EEC, 0x197FF8,
0x198150, 0x198230). The shim answers every socket call inside the game: a send
goes into a 16-slot ring and returns at once, and only the receive thread
sleeps when nothing has arrived, woken by a BIOS alarm every 8 hblanks once a
datagram is there (SS2 does not patch the kernel's alarm code). No game thread
waits for PiNE.LINK, so the frame rate is the unlinked one. The host only moves
datagrams between the two consoles' rings over PINE.

Both consoles report the same local address; the host labels each datagram
with its sender's own address, so each game sees a peer that is not itself and
connects. Which side a console plays is the game's Link ID setting, not the
port.

Because the game uses only its newest message, the router keeps at most 4
datagrams (2 messages) waiting per console (`Revision.latest`). In play the
receive thread can run a little less often than the peer sends (about 51-55
received per second against 59 sent on the Linux test machine); without the
cap the backlog filled and the link ran about a second behind, with it older
frames are dropped and the two countdowns stay within about 0.1 s.

Before hooking, PiNE.LINK checks the SHA-256 of the link code span
(0x196F10-0x1982D0: link init, receive thread, sender and the whole socket
library) and that the init word and the receive thread entry are still zero,
before and after each write; it writes the region, reads it back, writes the
nine call words and reads them back.

## What ran

Linux, stock PCSX2 2.9.129, SCPH-39001, software renderer, both emulators on one
4-core container, PiNE.LINK (`research.native_attach`) started first:

- Both consoles hooked during boot (code span loaded 1.8 s after start, link
  init at 8.0 s); `LINKED PLAY AVAILABLE` on both title screens.
- Link ID Player2 set on console 2, Linked Play, Story on both: the Tower
  Bridge mission on both with the partner's scope (`SNIPER 1` / `SNIPER 2`)
  shown on the other screen, both at full speed (30 FPS, 99-102 %), through two
  continues and the next game.
- Console 2 shot and hit an enemy (+100, TIME EXTEND, score 100) while console
  1 showed the partner's scope on the same boat and `PARTNER'S SHOT`.
- PiNE.LINK killed and restarted mid-session: both consoles re-adopted, title
  back to `LINKED PLAY AVAILABLE`, and a further linked Story game.
- With the 4-datagram cap: countdowns 28.58 / 28.65 s at the same moment.

Not run: Windows, a complete mission or Duel, a console closed mid-game.

## Tests

`research/ss2/test_ss2_native.py`: the pinned table, the shim's RPC table and
wake mode on model guest memory, the attach flow through the dedicated and the
shared (START_NATIVE) watchers, a late hook refused without writes, re-adoption
after a PiNE.LINK restart, the router's newest-only cap, and the launcher.
`SS2_ELF=<SLUS_202.43>` re-derives the call sites, code hash and the init and
thread words from the disc ELF.
