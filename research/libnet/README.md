# Shared LIBNET handoff shim

Cobra The Arcade, Time Crisis 4 and Tekken 5 Dark Resurrection all use Sony's EE
LIBNET. Their socket calls go through one routine, `sceSifMCallRpc` to IOP service
`0x80001201`, and that routine is 624 bytes long in every one of them. The native
link replaces that routine in RAM with a shim. The shim publishes each call to a host
mailbox, waits for the host's answer, and returns that answer as the IOP would.

Before this folder existed, Cobra and TC4 each had their own copy of the shim (four
`.S` files each). There is now one source and one table header per game:

| File | What it is |
|---|---|
| `libnet_handoff.S` | the routine replacement, in three completion modes |
| `libnet_fast_path.S` | the non-blocking fast path the host installs at `0x000C0080` |
| `games/<game>.h` | everything game-specific: addresses, contexts, limits, the host contract |
| `build.py` | assembles one game and mode; `--check` rebuilds every pinned image |
| `test_libnet.py` | build checks, Tekken build in an emulated CPU, Tekken tables against RAM dumps |

The source names no game. This works the same way the i.LINK games share
`research/rrv/ilsock_shim.S`, except that this shim is assembled per game, because it
replaces code in place and calls the game's own kernel wrappers with `jal`.

## Completion modes

| Mode | `LN_COMPLETION` | How the game thread waits |
|---|---|---|
| poll | 0 | loops on the game's timed sleep, 1 ms at a time, up to 30000 times |
| blocking | 1 | blocks once on a per-lane semaphore. An alarm from the game's timer library checks for the ack every 0.5 ms and signals that semaphore |
| nonblocking | 2 | blocking, plus the fast path, which answers sends and buffered receives in the guest straight away |

## Host contracts

Each table picks one contract. A contract fixes where the mailboxes live and what the
host has to seed. The mailbox words are the same in all three: `0` seq (guest),
`4` ack (host), `8` op, `12` send bytes, `16` reply bytes, `20` result, `24` fault.

| | `LN_CONTRACT_IMAGE_RECORDS` | `LN_CONTRACT_CONTEXT_MAILBOX` | `LN_CONTRACT_MAILBOX_TABLE` |
|---|---|---|---|
| Used by | Cobra EX, Cobra JP | TC4 | Tekken 5 DR (TED1, TEDL) |
| Contexts | two static ones (TX, RX) | up to three static ones | any context bound to the service (allocated on the heap, one per thread) |
| Buffer | context+0x40 | context+0x40 | the caller's (`a3 = t1`) |
| Entry also checks | end argument, reply > 0, service ID, buffer size, context semaphore | (none) | as Cobra, but the bound buffer size may be 0x800 or 0x840 and must hold the send and the reply |
| Mailbox | inside the image (+488 for poll, +528 for the other modes) | context+`LN_MB_OFFSET` | a slot in a table of 64-byte slots at `LN_TABLE`. Each call claims a free slot with interrupts off and releases it when it returns. +40 is the calling context (0 = free), +44 the request buffer |
| Semaphore | host seeds id -1 and the handler address. `ee_sema_t` at image+600 | id+1 at +28 (created on first use), id at +36, built on the stack | as TC4 |
| Modes | poll, blocking, nonblocking | poll, blocking, nonblocking | poll, blocking (no fast path yet) |
| Fast path | always called | called once the magic `PLNB` is at `0x000C0010` | (none) |
| Fault | parks the thread (dispose the session) | returns -1, fault word set | as TC4. The faulted slot stays claimed |
| All slots busy | (not applicable) | (not applicable) | sleeps 1 ms and tries again |

These differences are kept exactly as before, so Cobra and TC4 behave the same as
they did. `build.py --check` and `BuildTests` show that the shared source produces
the same bytes as every committed `.hex` (Cobra EX/JP poll, blocking, nonblocking
and fast path; TC4 poll, nonblocking and fast path). They also show it produces
the same bytes as TC4's blocking build, which is pinned by hash in the test. The
hosts load those `.hex` files and check them by hash, unchanged.

Bringing Cobra onto the TC4 contract would leave just two contracts. That needs a
live A/B on Cobra and is not part of this change.

## Adding a game

1. Find `sceSifMCallRpc` (its one caller is the libnet multi-RPC routine) and check
   that it is 624 bytes long. Then find the game's `WaitSema`, `SignalSema`
   (syscall stubs `0x44` and `0x42`), its timed sleep, and the `SetTimerAlarm` that
   the sleep calls.
2. Pick the contract that fits how the game's libnet keeps its contexts, and write
   `games/<game>.h`.
3. Build it: `python -m research.libnet.build <game> blocking`.
4. Add the game to `SUPPORTED` in `test_libnet.py`, with a static check against the
   game code where possible.

## Tekken 5 DR

The values in `games/t5dr_ted1.h` and `games/t5dr_tedl.h` come from the saved EE RAM
dumps (`t5dr-link/multicab/ram-dumps`), and `Tekken5TableTests` checks them there:

| | TED1 | TEDL |
|---|---|---|
| `sceSifMCallRpc` (replaced, 624 bytes) | 0x32AC10 | 0x3311B0 |
| WaitSema / SignalSema | 0x34C320 / 0x34C300 | 0x3528A0 / 0x352880 |
| timed sleep / SetTimerAlarm | 0x34D358 / 0x357578 | 0x3538D8 / 0x35DAF8 |

T5DR's libnet allocates a 0x64-byte record per thread on the heap (0x3258B8). The
context sits at record+0x14, and the buffer is allocated separately, with its
pointer at record+0x54. That means the TC4 contract cannot be used, for two
reasons. First, there is no static context list to check against. Second,
context+0x7C0 is just other heap memory. The mailbox table contract keeps the
mailboxes at a fixed address the host can scan, and each one records its context
and buffer. The static interface contexts that carry the boot-time calls (ops 30,
52, 8, 9, 7 and so on, TED1 `0x35CFB00`, TEDL `0x34FB9C0`) are bound with a
0x800-byte buffer, not 0x840, so the entry check accepts any bound size up to
0x840 that holds the send and the reply. Contexts keep accumulating over a session: live runs saw 5 per VM
after one match, with new heap addresses for each connection. Because of that, a
slot belongs to a call, not to a context, and is freed when the call returns.
The tables use 16 slots, one per call in flight. libnet runs on 10 threads. Every context is bound with a 0x840-byte buffer (`sceSifMBind` at
0x329C88), so the Cobra-style service and size checks still apply.

Found in the Tekken thread's live runs (`t5dr-native/README.md`): `0x000C0000` to
`0xFFFFF` is zero in both builds. libnet is called from threads 1, 8 and 11 to 18,
and only a few of them block at the same time. Slots are tied to calls, never to
thread IDs, and if all of them are busy a call waits. BIOS `SetAlarm` handlers never fired in that
kernel. This shim uses the game's own timer library instead (`SetTimerAlarm`, the
same call the game's timed sleep makes), but that has not been run live on T5DR.

Live on 2026-12-13 (`docs/games/tekken-5/t5dr-native-link.md`): the blocking
build's `SetTimerAlarm` handler fires on T5DR, and every call completed. The
host is `research/t5dr` (`t5dr_native.Router`), and it is wired into `Start.cmd`'s
watcher. The poll build is pinned too, but it isn't suitable for play: it gives
up after 30 s, and the monitor's accept and receive calls wait longer than that.

### Host rule: discard late replies

The Tekken host must associate each reply with the original slot, sequence,
context and buffer. If that call has timed out, faulted, released its slot or
been replaced, discard the reply without writing its body, result or ack. The
caller may already be using the buffer for another request. A faulted slot
remaining claimed does not keep the caller's buffer reserved.

`research/t5dr` does this: just before writing, it re-reads the slot's sequence,
ack, fault, context and buffer. It writes the body and result, then the ack in a
separate write. PINE has no compare-and-write, so a gap between that check and
the write remains. In the blocking build a published call can only end without
the ack through a kernel error, which faults the slot, so the gap only matters
if such a fault lands in it.

## Not in scope

The code review recommended a frame lock in the shared i.LINK shim
(`research/rrv/ilsock_shim.S`) to stop desync at emulator speed. That needs host
pacing across both VMs, so it is not a small change and is not in this one.
