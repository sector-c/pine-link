# Cobra native link: non-blocking completion (default)

2026-12-09. Base: research/cobra-native-in-place-beta at 71df411, with the
blocking-completion work (cobra-blocking-completion.md) folded in.

## Result

| Linux, 2 × PCSX2x6 v0.2.22, software renderer | FPS / VPS |
|---|---|
| Cobra EX standalone (no link) | 60 / 60 |
| Native, polling build (`poll`) | ~30 / 60 |
| Native, blocking build (`blocking`), with or without a 1 ms receive timeout | 30 / 60 |
| **Native, non-blocking build (`nonblocking`, new default)** | **58–60 / 58–60** |

Gameplay on the non-blocking build, both revisions, linked (mode 3, good 32)
the whole time:

- **EX**: 590 s. Coins, both cabinets started together, cooperative (Cobra and
  Lady), Normal, the Psycho-Shot tutorial, the opening cinematic and about 8
  minutes of Story 1 Area 1 combat with pedal, trigger, Psycho-Gun charge and
  release, reloads and a time-out. Scores 5,000 / 5,800, no crash, no stall.
  19,632 / 19,643 packets each way, none dropped.
- **JP**: 273 s. Same route to cooperative combat; tutorial and cinematic at
  60 FPS; scores 5,800 / 6,900. 11,348 / 11,321 packets, none dropped.
- During gameplay this test machine (4 cores, two software-rendered
  emulators) ran at 40–50% speed with FPS equal to VPS. That is host CPU, not
  the link: in attract mode, where the CPU keeps up, both cabinets hold 60.

## Why the earlier builds ran at 30 FPS

PCSX2 does not spread emulated time evenly over wall time. It runs a frame's
emulation as fast as it can and then sleeps in the frame limiter until vsync is
due. A game thread waiting for the PINE host leaves the EE idle, so emulated
time races to the end of the frame in a fraction of a millisecond, and the
host's reply (1–2 ms of wall time) lands at the next vblank. Every host round
trip inside a frame therefore cost a whole vblank. Half emulator speed, an
extra 8 ms of send delay and a 1 ms receive timeout all left the game on
exactly 2 vblanks per frame, which is what this predicts. No completion scheme
in which a game call waits for the host can reach 60 FPS.

## Design

`cobra_handoff_nonblocking.S` is `cobra_handoff_blocking.S` with one hook (a
`jal` to the fast path right after the context lock is taken). All validation
is kept, including the context header checks. 520 bytes, same 624-byte
footprint and record layout as the blocking build.

`cobra_fast_path.S` (264 bytes) and two rings are written by the host into the
gap between the EE kernel and the game ELF:

| Guest address | Contents |
|---|---|
| 0xC0000 | send head (guest), send tail (host), receive head (host), receive tail (guest) |
| 0xC0040 | the 64-byte "no data" receive reply (-500) |
| 0xC0080 | fast-path code |
| 0xC1000 | 8 send slots of 0x880 bytes |
| 0xC6000 | 8 receive slots of 0x880 bytes |

- **Send (op 14)**: the fast path copies the request into the next send slot,
  publishes it and writes the normal reply (count, 0) at once. The host drains
  the ring every pass and queues the packet for the peer with the same checks
  as before (`Service.ring_send`). A full ring falls back to the mailbox.
- **Receive (op 13)**: the host puts queued packets into the receive ring
  already formatted as the reply (`Service.ring_receive`). If a packet is
  there the fast path copies it and returns at once. If the ring is empty, the
  call uses the blocking mailbox as before, so the receiver thread sleeps
  instead of spinning (returning "no data" at once starved the game thread and
  froze rendering).
- **Order**: the host never fills the receive ring while a mailbox receive is
  pending, and answers a mailbox receive with "no data" when the ring still
  holds packets (`ring_yields` in the samples), so the game always takes the
  older packets first.
- Every other RPC (socket setup, interface queries, close) uses the blocking
  mailbox unchanged.

## Is the ring region free?

- Install refuses to start unless 0xBF000–0xCB3FF (the region plus 4 KiB on
  each side) is all zero at the cold window.
- Every full guard re-reads the fast-path code; every one-second sample
  re-checks the 4 KiB margins. Either change stops the session.
- In both gameplay runs above, the whole gap 0xAC000–0xFFFFF outside the
  region was checked to be zero once a second (test-only audit). It stayed zero
  through boot-to-combat on EX and JP.
- 0x80000–0xFFFFF is the conventional free gap between the EE kernel and ELFs
  linked at 0x100000.

Not covered: later stages, continues after a game over, the service menu and
network test screens.

## Running it

`beta-tests/TEST_COBRA_NATIVE.cmd` (EX) and `TEST_COBRA_NATIVE_JP.cmd` now set
`PINE_COBRA_NATIVE_COMPLETION=nonblocking` unless it is already set. For an
A/B run set it to `blocking` or `poll` first. `PINE_COBRA_RX_TIMEOUT_MS` only
matters for receives that reach the mailbox (default 1 s).

## Tests

`research/test_cobra_handoff_nonblocking.py`: build reproducibility against the
committed .hex files and the unlock offset; the fast path in the Unicorn model
(send completes without the host, ring wrap and full-ring fallback, buffered
receive, empty ring and other ops use the mailbox, oversized reply falls back,
header checks kept); the host rings against a model memory (send to peer
receive in order, 8-slot limit, no buffering past a pending mailbox receive,
mailbox receive yields to buffered packets, bad sends and foreign counter
writes stop the session). Cobra suite: 123 tests pass.
