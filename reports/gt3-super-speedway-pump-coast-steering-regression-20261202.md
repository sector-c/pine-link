# GT3 Super Speedway: bounded dual-console pump/coast controller checkpoint (2026-12-02)

## Scope and outcome

Research branch only; **no production/main relay change**. The previous live milestone remains two original GT3 USA v1.10 guests on Super Speedway, 3,481/3,482 completed PFIS requests, with a two-lap finish **not verified**. The latest supplied checkpoint ended before further race validation. This report describes a controller fix and simulated regression tests, **not a new live race**.

## Reproduced steering bug

The old `steer_race.py` advanced `next_pulse` into the future after the first steering period. The subsequent expression `(now - next_pulse) < pulse` evaluates true for a negative offset, so the key can remain held for almost the entire next interval, despite a requested 150-ms pulse every 1.2 seconds. This is a verified code defect and a possible contributor to wall contact, not proof of the particular earlier collision cause.

## Research controller changes

- Steering now calculates phase relative to a monotonic start, releasing steering between actual bounded pulses.
- Throttle is cycled separately on each guest, with a default **62% on / 38% coast**, `0.7 s` duty period. A duty cycle is **not** a speed limit.
- A pair of independent directions (`left`, `right`, or `straight`) can be selected, preventing a mandatory shared steering command.
- Optional external, independently observed speeds allow per-car throttle cutoffs with 5-mph re-enable hysteresis. A JSON sample must include `timestamp` (Unix seconds) and `speed_mph` (two readings), be updated atomically by a separate HUD observer, and be fresher than 1.5 seconds. Bad, stale, or absent feedback aborts the bounded drive and releases both guests' inputs.
- The controller itself sends only XTest keyboard events; it does **not** open or read a PINE socket. Existing host/monitor PINE reads must still be serialized in the disposable test harness.
- All left/right/throttle keys receive independent best-effort release in the controller's cleanup path.

## Test evidence and limits

A focused local implementation of the updated control logic passed **11 deterministic tests** for independent directions, actual steering release after each period, throttle coast intervals, per-guest speed cutoff, feedback validation/staleness and cleanup after failure. Corresponding expanded regression tests were committed to this research PR. **No real emulator steering, lap increment, or results-screen transition has been verified for this change.** The observed safety guard cuts *throttle*, not brakes, so it cannot mathematically guarantee the speed will never exceed the selected threshold.

## Two-display XTest smoke test

After extracting the supplied PCSX2 AppImage, a separate focused host-only input test started two independent Xvfb X11 displays (`:191`, `:192`). The updated `X11Pad` reported real `XTestFakeKeyEvent` success, and `XQueryKeymap` confirmed **K held only on :191** and **D held only on :192**. Both keys were then released and queried as up. This passes independent X11 input delivery and cleanup, **not gameplay steering, PCSX2 focus binding, or race completion**.

## Resume procedure for a real two-lap verification

1. Restore two **owned disposable** GT3 USA v1.10 PCSX2 instances, the original automatic no-pause guest installer, and the existing relay. Keep the working main relay and other user sessions untouched. Ensure each process and PINE socket has exclusive ownership and serialized request/reply reads.
2. Enter the two-lap Super Speedway race and **visually confirm both original race HUDs** before injecting controls. Retain PFIS requests/completions, host-fault counters, and screenshot checkpoints on both guests.
3. Start with short, visually observed throttle/coast cycles; e.g. `python -m research.gt3.steer_race --display :191 :192 --confirmed-race-huds --seconds 5 --directions left left --period 1.2 --pulse .15 --throttle-period .7 --throttle-duty .62`. This is **open-loop**, and its parameters are hypotheses to tune, not a proven racing line.
4. Only when a separate observer is publishing current HUD speed readings can a per-car cutoff be requested with `--speed-feedback-json /tmp/gt3-speeds.json --max-speed-mph 65`. The 65-mph threshold is a conservative initial experiment, **not a measured safe cornering speed**. Without observed HUD values, limit runtime and review both screens between cycles.
5. Abort and recover when either guest shows wrong-way, a barrier stop, missing race HUD, or stale telemetry. Do not infer two completed laps from elapsed time, traffic count, or a single guest's forward motion.
6. **Pass gate:** screenshots show lap counter 2/2 and the genuine finish/results transition on both consoles; final traces independently show PFIS requests and completions without errors; all owned processes and held keys cleanly release. Until then report **two-lap finish unverified**.

## Environment transfer note

The previous disposable live emulator processes and runner/evidence package are **not present in this new conversation runtime**. Supplied multipart archives include a Linux PCSX2 2.9.129 AppImage, PS2 BIOS files and a GT3 USA v1.10 ISO; emulator files can be extracted, but merely possessing the binaries does not recreate the research host, configured dual profiles, or the previous live process state.
