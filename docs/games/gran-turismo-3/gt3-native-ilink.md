# Gran Turismo 3 A-spec: native i.LINK link (experimental)

Retail disc: Gran Turismo 3 A-spec USA v1.10 (PBPX-95503 / CRC 8AA991B0).
Code: `research/gt3/`. No `.protocol` file is read. This replaces the relay
(`gt3-pine-relay-v1`, [GT3 PINE relay](gt3-pine-relay.md)) for this disc when
`START_NATIVE.cmd` is used; do not run both on the same emulators.

## Use

1. Run `START_NATIVE.cmd` first (Linux: `python -m research.native_attach`).
2. Start both emulators and the game the way you normally do, PINE on 28011
   (console 1) and 28012 (console 2).
3. On both consoles: Arcade Mode > i.LINK Battle > Compete, then pick course,
   car, transmission and tyres as usual.

Messages per port: `GAME BOOTING, WAITING FOR GRAN TURISMO 3`,
`PINE.LINK CONNECTED (CONSOLE n, GT3 USA 1.10)`, then `LINK RUNNING. CTRL+C TO
STOP. ON BOTH CONSOLES: ARCADE > i.LINK BATTLE.` once both are hooked.

GT3 can be hooked at any time outside a linked race, so starting PiNE.LINK
after the games have booted is fine (there is no code 1). If a console is in
a linked race when PiNE.LINK finds it, the port prints `FINISH OR QUIT THE
CURRENT i.LINK RACE TO CONNECT` and hooks it once the race is over.
`PINE.LINK CONNECT FAILED. HARD RESET GAME TO TRY AGAIN. (CODE n)`: 2 = the
link code did not verify, 3 = the shim region at 0x000C0000 was not free.
Restarting PiNE.LINK picks up consoles it hooked earlier. Dedicated watcher
for debugging: `python -m research.gt3.gt3_attach --slots 28011 28012`
(samples every 10 s, including `steps_per_s`, the race exchange rate).

## How it works

GT3 does not use a socket stack. Its link thread (`link_thread_step`, priority
4) calls `pdi1394_exchange` once per race frame: this console's 0x7C-byte frame
goes out and the frames of all nodes come back in `g_linkRecv`. The main loop
never waits on the thread; it polls the done semaphore and skips a frame while
the exchange is still running, so both consoles step together. Menus and the
lobby use 8-byte messages (`pdi1394_send_msg`, RPC 'PFIM'), which the IOP
hands to the other consoles' EE servers ('PFWE', fno -4).

PiNE.LINK hooks four calls (addresses from the gt3-decomp sources, checked
against the disc and live memory):

- the three `jal pdi1394_exchange` in `link_thread_step` (0x22CED0 first
  exchange, 0x22CF30 command exchange, 0x22D05C normal exchange) go to the
  shim's exchange entry;
- the `jal sceSifCallRpc` in `pdi1394_send_msg` (0x26E8F0) goes to the shim's
  message entry. The game's own local loopback after that call is kept.

The shim (`gt3_shim.S`, 1.3 KiB of code in a 0x1900-byte region at
0x000C0000) keeps one ring each way for frames and for messages. An exchange
queues this console's frame keyed by its sequence number, then returns the
peer's frame of the same sequence in slot 1 (own frame in slot 0, as the IOP
would). If the peer's frame is not there yet, only the link thread sleeps on a
semaphore; an alarm (GT3's own patched SetAlarm syscalls 0xFC / -0xFE, every 8
hblanks) wakes it when the frame arrives, the session ends or the peer is
gone. A small deliver thread hands received messages to the game's own PFWE
server function (`pdi1394_rpc_server`, fno -4), exactly as the IOP would.

The host only moves frames and messages between the two regions and writes
the bus status block (`s_pdi + 0xB8`: own GUID first, then the peer's, node
count, mask, and the "link up" word that the race's pause and wait states
check) plus `g_linkResetNodes`, so the game shows Console IDs 1 and 2. If a
console disappears, the other is told the peer is gone: its pending exchange
returns an END command and its status shows one node, so the race ends with
the game's own connection error instead of hanging.

Before hooking, PiNE.LINK checks the SHA-256 of the two code units (T473 link
session 0x22CB58-0x22DA98, pdi1394_rpc 0x26E3E0-0x26F538), that
`pdi1394_init` has run (driver magic words) and that no race session exists
(`g_linkGoSema` = -1), before and after each write. It writes the region, reads
it back, writes the four call words and reads them back.

## What ran

Linux, stock PCSX2 2.9.129, SCPH-39001, software renderer, both emulators on
one 4-core container:

- Both consoles hooked (during boot, and again after booting with PiNE.LINK
  started late); restarting PiNE.LINK re-adopted both.
- i.LINK Battle lobby: Console IDs 1 and 2, Compete; about 940 messages each
  way, 0 dropped.
- Super Speedway race: both cars driving, positions agreeing on both screens,
  lap timers within a frame or two of each other. 2,065 exchanges each, 0
  frames dropped, never given up. START on console 2 paused both consoles;
  Continue resumed both, still linked.
- Rate: 23-25 exchanges per second, which is the frame rate both emulators
  reached on that machine with the software renderer (the race clock ran at
  about the same fraction of real time). An unlinked comparison in the same
  scene was not run.

Not run: Windows, a full race to the results screen, quitting from either
side, a console closed mid-race, hardware renderer frame rate.

## Tests

`research/gt3/test_gt3_native.py`: the shim in Unicorn with a model of the
BIOS calls (exchange, wait, purge, peer gone, session end, full rings, start
faults, messages, deliver thread, alarm handler), the host router, the attach
flow through the dedicated and the shared watchers on model memory (mid-race
wait with no writes, changed code), the region image, and that
`gt3_shim.hex` matches `gt3_shim.S`. `GT3_CORE=<CORE.GT3 or its decoded
image>` re-checks the code hashes and call sites against the disc.
