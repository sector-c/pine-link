# TC4 native link: non-blocking completion (default)

2026-12-10. Base: research/cobra-native-in-place-beta at 71df411 with the Cobra
non-blocking work and the TC4 in-place launcher folded in. Same design as
[Cobra non-blocking completion](../cobra/cobra-nonblocking-completion.md).

## Result

| Linux, 2 × PCSX2x6 v0.2.22, software renderer, attract mode linked | Link frames/s | FPS |
|---|---|---|
| Native, polling build (`poll`) | ~20 | ~20 |
| Native, polling build with a 1 ms receive timeout | ~33 | ~32 |
| **Native, non-blocking build (`nonblocking`, new default)** | **~60** | **57–61** |

Co-op gameplay on the non-blocking build (420 s, link mode 3 for 396 of the
409 one-second samples after both cabinets came up):

- Two coins on each cabinet, mirrored co-op selection, the weapon tutorial and
  the opening cinematic with matching timers on both screens, all at 57–61 FPS.
- Prologue combat: the master scored 1,280 and the cleared enemies disappeared
  on both screens. No crash, no stall. 23,436 / 23,813 packets each way, none
  dropped after the sockets opened.
- In combat both cabinets ran at 25–33 FPS. This 4-core test machine is
  resource-constrained: the same scene with the link off (unmodified game, single
  player on both cabinets) also runs at only 38–49 FPS, and the emulator CPU
  threads show the same load in both runs. The link host and the input script
  share the same 4 cores during the linked run. Additional link overhead has
  not been ruled out; Windows performance comparison is pending.
- One brief link drop at 31 s (attract, before coin-up), which the game
  recovered from by itself. Attract drops happen with the polling build too.

## How it works

Same as Cobra. TC4's network calls are serviced by the in-RAM LIBNET shim at
`0x10d580`; the non-blocking shim (536 bytes) adds a guarded hook that jumps to
a fast path at guest `0x000c0080`:

- **Send (op 14)** is copied into a guest send ring and answered at once with
  the byte count. The host drains the ring each pass.
- **Receive (op 13)** takes the next fully formatted reply from a guest receive
  ring that the host pre-fills. When the ring is empty the call falls back to
  the mailbox, so the receiver thread sleeps as before.
- The host never fills the ring while a mailbox receive is pending, and answers
  a mailbox receive with -500 (retry) when the ring already holds data.

Ring region at guest `0xC0000` (`0xA400` bytes): header words at +0 send head,
+4 send tail, +8 receive head, +0xC receive tail, +0x10 magic `PLNB`; fast path
code at +0x80; 8 send slots at +0x1000 and 8 receive slots at +0x6000, stride
`0x880`. The host writes the region only after checking it is zero, and writes
the magic word last. The hook does nothing until the magic is present, so the
shim is safe whether the host connects before or after the game reaches it.

Integration hardening: both rings carry a session epoch (header +0x14,
slot +4 epoch); receive slots also carry a socket handle (slot +8). Closing
either socket retires both queues and publishes a new epoch before acknowledging; the guest discards
stale receive slots using only its own tail; the host retires old-epoch sends.
Mailbox send fallback drains older ring items first; mixed shim pairs are
rejected. These corrections were checked
with offline regression tests, not the original live gameplay trial.

## Use

`beta-tests/TEST_TC4_NATIVE.cmd` now sets `TC4_RPC_COMPLETION=nonblocking`
unless it is already set. The 1 ms receive timeout is no longer set by default,
because the non-blocking build does not need it; it is still applied by default
when `TC4_RPC_COMPLETION=poll`. `TC4_RX_TIMEOUT_MS=off` disables it.

## Not yet tested

- Windows. The Windows route installs the shim at the paused cold window
  (fileless) instead of staging an ELF copy; the install code is length
  agnostic and the hook is magic-guarded, but it has not run live.
- Hardware rendering, full stages, game over and continue, and the US release.

## Evidence

`reports/evidence/tc4-nonblocking-20261210/summary.json`. Tests:
`research/tc4/test_nonblocking.py` (shim build and pins, a Unicorn model of
the fast path for send, receive, empty ring and decline, and the host ring
rules), plus `test_automatic_windows.py`.
