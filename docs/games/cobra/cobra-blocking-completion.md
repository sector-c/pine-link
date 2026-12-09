# Cobra native RPC: blocking completion candidate (offline only)

> **Update, same day:** TC4 showed the game's timed sleep runs on Sony's timer
> library, `sleep(1000)` = 1 ms. Cobra is the same (EX: TimerUSec2BusClock
> 0x182c00, SetTimerAlarm 0x182db0, handler 0x178318; JP: 0x182d40, 0x182ef0).
> The build now arms Cobra's own SetTimerAlarm (handler returns 73728 bus
> clocks to re-arm, 0 to stop; iSignalSema then `sync; ei`, as the game's own
> handler does) instead of BIOS SetAlarm/iSetAlarm. 512 bytes. The equivalent
> TC4 build links but does not fix the TC4 frame-rate drop
> (docs/games/time-crisis/tc4-blocking-completion.md).

2026-12-09. Base: research/cobra-native-in-place-beta at 71df411.

## Problem being tested

The native handoff (`cobra_handoff_retained.S`) publishes a request, then
loops on Cobra's own timed sleep (`SLEEP`, argument 1000) until the host
acknowledges it. That sleep creates a semaphore, sets an alarm, waits and
deletes the semaphore on every pass. The original LIBNET RPC routine waits
once and is woken by the SIF completion. So with the replacement, the game
thread only notices completion when a sleep ends, and every poll goes through
the same kernel timer and semaphore machinery that movie playback and other
threads use. The unit of the 1000 argument was never established, so the
real per-poll delay is unknown. Every host timing in earlier traces was
measured on the Python side and does not show how long the game thread
actually slept.

This is a hypothesis for the slowdown and FMV stall, not a confirmed cause.

## Candidate

`research/cobra_handoff_blocking.S` keeps the same validation, context lock
and host request/ack contract. After publishing a request it:

1. creates one binary completion semaphore per lane on first use and keeps it;
2. returns at once if the host already acked;
3. otherwise sets one alarm (8 horizontal blanks) and blocks once in WaitSema;
4. the alarm handler runs in interrupt context, with no thread switch. It
   re-arms itself with iSetAlarm until the ack matches, then calls iSignalSema
   once. If re-arming fails it signals anyway; the thread sees no ack and
   faults (the context lock is kept and the session must be disposed, as before).

Like the original IOP completion there is no guest-side timeout. The host
keeps its own 10 s request deadline and retires the session.

Image (624 bytes, the original footprint): 528 bytes of code, TX record at
+528, RX record at +564 (36 bytes each), shared `ee_sema_t {0,1,0,0,0,0}` at
+600. Record words 0..24 are unchanged (seq, ack, op, send, reply, result,
fault); +28 is the semaphore id (host seeds -1), +32 the handler address
(host seeds). `cobra_runtime_trial.Layout` builds the image and the host
`Port` uses the layout's record offsets. Full guards compare all 528 code
bytes.

Syscall numbers and calls: CreateSema 0x40, SignalSema 0x42, iSignalSema
-0x43 and WaitSema 0x44 match Cobra's own wrappers (EX 0x177060..0x1770a0),
and SetTimerAlarm is the routine Cobra's timed sleep calls. The Cobra suite
now runs with the original CBRLOADs from the CTA dongles: 110 tests, none
skipped.

## Selecting the build

The Windows native launcher now uses the blocking build by default. For an
A/B comparison with the earlier polling build:

    set PINE_COBRA_NATIVE_COMPLETION=poll
    beta-tests\TEST_COBRA_NATIVE.cmd
    set PINE_COBRA_NATIVE_COMPLETION=

`events.jsonl` starts with `{"event": "rpc_completion", "mode": ...}`.

## Offline evidence

`research/test_cobra_handoff_blocking.py` runs the compiled EX and JP code in
Unicorn (MIPS64 little-endian) with a model kernel and a model host that acks
after N alarm ticks. It checks: one completion wait woken by exactly one
iSignalSema; semaphore created once and reused across requests; no alarm when
the ack is already there; failed re-arm faults with the lock retained; invalid
requests make no syscalls; an existing fault is retained. Seven tests. The
Cobra research suite: 110 tests, 13 skipped (original ELFs not present).

Not modeled: real BIOS alarm timing and latency, thread priorities, the IOP
side, D-cache. No emulator run. The relay remains the reference; this stays
experimental until a Windows A/B shows the native build matches the relay on
attract FMV, the Psycho-Gun tutorial and combat.

## Open question kept separate

The host `Service` models the native receive timeout argument (1000) as one
second. Its real unit is also unestablished. Earlier Linux traces show RX peaks
of about 1,004 ms, which is that modeled timeout expiring. If the original
returns much sooner, a blocked receive could also hold up the game. This
candidate does not change it.
