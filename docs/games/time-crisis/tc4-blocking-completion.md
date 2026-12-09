# TC4 native LIBNET shim: blocking completion A/B (live, Linux)

2026-12-09. Base: research/cobra-native-in-place-beta 71df411 plus the Cobra
blocking-completion candidate. Stock PCSX2x6 v0.2.22 Linux AppImage, System 256
BIOS r27v1602f, original NM00032 HDD and JP dongle, TC4LOAD SHA-256
eae3aed7…415c (matches the pin). Two disposable cabinets on private Xvfb
displays, software renderer, 4 host cores. The shim is baked into a disposable
staged ELF copy (`stage_rpc_handoff.stage`); cabinets start unpaused and the
existing `live_rpc_handoff.run` provider services them.

## What TC4's own code says

* TC4 replaces the same 624-byte LIBNET multi-RPC routine (0x2d8620..0x2d8890)
  as Cobra. Its only caller is the wrapper at 0x2d8890; no global LIBNET lock.
* The game's timed sleep (0x10e5d8) is CreateSema, then Sony's timer library:
  `TimerUSec2BusClock` (0x119100, 147.456 MHz bus clock) and `SetTimerAlarm`
  (0x1192b0), handler 0x10e818 = iSignalSema(arg) then `sync; ei`, returns 0.
  So `sleep(1000)` in the polling shim is **1 ms**, not a frame.
* Wrappers in the ELF: CreateSema 0x40, SignalSema 0x42, iSignalSema -0x43,
  WaitSema 0x44. No BIOS SetAlarm (0x18) wrapper is used.

## Blocking build

`research/tc4/rpc_handoff_blocking.S` (504 bytes, same validation, lock and
mailbox contract as `rpc_handoff.S`). One completion semaphore per context,
created on first use (id+1 at mailbox +28, id at +36). It arms the game's own
`SetTimerAlarm` for 0.5 ms; the handler returns 73728 bus clocks to re-arm
until the host ack matches, then calls iSignalSema, `sync; ei` and returns 0.
The thread blocks once in WaitSema. Select with `TC4_RPC_COMPLETION=blocking`
(default `poll`, the qualified 360-byte shim).

## Live results

Both builds link (state 3 on both, roles 0/1, error 0) about 20 s after boot
in every run (13 runs).

In-game FPS from the emulator status bar, sampled every 15 s:

| Run | FPS | VPS | Speed |
|---|---|---|---|
| Standalone original TC4LOAD, no link | 60 | 60 | 99–101% |
| Standalone + PINE polling at ~430 passes/s | 60 | 60 | 99–101% |
| Native link, polling shim | 18–20 | 59–60 | 98–100% |
| Native link, blocking shim | 15–18 | 59–61 | 99–101% |
| Native link, polling, +8 ms added to every send | 17–20 | 60 | 99–101% |

Native link frame counter / sends per second over the linked window:
polling 20.0 / 41.5, blocking 16.9 / 44.4 (one pair each; other runs vary by
about ±3 frames/s between runs of the same build).

Host timing (polling run): send handled in 0.03 ms median, provider pass every
1.7 ms median, a receive waits 8.8 ms median for data, the guest issues the
next send 23 ms after the previous one completes and the next receive 14 ms
after the previous one completes. Holding the interface event poll for 10 ms
instead of 500 ms changed nothing (20.5 frames/s).

## Conclusions

* The symptom reproduces on TC4: 100% emulator speed, 60 VPS, but about a
  third of the standalone frame rate once the native link is up.
* Replacing the timed-sleep polling with a single blocking wait does not
  change it. The polling loop is not the cause on TC4.
* The frame rate does not follow send latency (+8 ms per send lowers the send
  rate by 22% but not FPS), host speed, or PINE load. Something else in the
  linked game holds the frame rate near 20; it is not yet identified.

## Not done

No cooperative play or combat in these runs (attract only). No relay
baseline: TC4 has no working gameplay relay to compare against. Software
rendering. Evidence: `reports/evidence/tc4-blocking-completion-20261209/`
(provider summaries, status-bar crops, the driver script).

## Follow-up: what holds the frame rate (same day)

* Half emulator speed (`NominalScalar=0.5`): still exactly one game frame per
  3 vblanks (10 FPS at 30 VPS). The limit is structural, not host latency.
* Send queue (`0xC20FDC`) is empty 93% of samples; RX_READY usually holds a
  block. Savestate thread dump: game loop (entry 0x348090, priority 95) waits
  on its vsync semaphore; receiver (0x362130) and interface (0x362bf0) threads
  sit in the shim's timed sleep.
* Packet log: per game frame one data block (0x1000) and one control block
  (0xd007/0xd008), one send per vblank.
* **Receive timeout.** TC4 calls RecvFrom with timeout 500 and the provider
  held every receive until a datagram arrived. Answering an empty receive with
  the native timeout (-500) after 0.5, 1 or 2 ms raised linked attract from
  18–20 FPS to 27–45 FPS (mostly 30–35), with both builds; link stays 3. The
  error word reads 4 on some samples (likely the timeout status) and clears.
  Enabled with `TC4_RX_TIMEOUT_MS=1`; unset keeps the qualified behaviour.
  Cobra's host modeled its timeout 1000 as one second; the Cobra runner now
  takes `PINE_COBRA_RX_TIMEOUT_MS` (e.g. 1) for the same A/B.
* With the timeout, half speed still gives one frame per 2 vblanks, and +8 ms
  per send changes nothing (28–30 FPS). The remaining 30 → 60 gap is another
  structural wait, not yet found.

Evidence: `reports/evidence/tc4-rx-timeout-20261209/`.
