# GT3 original USA v1.10: two-console PFIS race traffic qualified; steering is still open

Date: 2026-12-02. Disposable stock PCSX2 2.9.129, original unmodified game, automatic **no-pause** guest-installed 13-hook adapter and existing PINE-only host relay. Evidence: local dual-auto-live-v8/trace.jsonl and both console screenshots.

## On-track live results

The automatic installer reached status 2 on both guests. Both original game consoles reached Super Speedway race HUDs; Console 1 responded to acceleration during the race. The host stayed connected during a 514-second observation window. The final trace says:

| Counter | Console 1 | Console 2 |
|---|---:|---:|
| Original PFIM requests (and published completions) | 2,264 | 1,721 |
| Original PFIS requests | **3,481** | **3,482** |
| PFIS completions published | **3,481** | **3,482** |
| PFIS frames submitted | **3,481** | **3,482** |
| PFIS failure/future/cancelled replies | 0 | 0 |

Total native RPC requests = **10,948**, total completed = **10,948**, published callbacks = 3,987, host faults = 0. Original guest installer statuses were `[[2],[2]]`. The two explicitly owned PCSXS2 processes were subsequently disposed; there are no surviving research guest processes.

This **passes the two-console PFIS race traffic milestone** and is stronger than a mere screenshot of a running race. It does **not** confirm synchronized remote-car positions, a completed lap, two-lap race results, or production-safe shutdown/re-attach behavior.

## Driving input gap

The on-track test used Cross/K acceleration but not deliberate steering. Late screenshot `checkpoint-502-1.png` shows a console at 0 mph with the car/camera against the outside wall, still on lap 1/2. The game did not reach a results screen. Thus a successful PFIS data flow does not imply successful automated driving.

From this profile's original PCSX2 Pad1 key bindings: `K` = Cross/throttle, `A` = analog left-steer, `D` = analog right-steer; `Left`/`Right` are D-pad alternatives. New `research/gt3/steer_race.py` sends bounded two-display steering pulses while holding throttle and **always releases inputs on completion or error**; it refuses to run until the operator explicitly confirms both racing HUDs. It is **open-loop steering, not computer vision**. Five synthetic input/cleanup unit tests pass; live steering/finish is **not yet tested**. No attempt is made to claim autonomously completed laps.

## Next validation

Run a new disposable two-console no-pause race with the same bridge and confirmed racing HUDs. After verifying the original PFIS stream, run limited steering cycles on both, inspecting screenshots/speed and adjusting manually between cycles; stop or recover if a car lodges at the wall. Verify lap-count progress and a real 2-lap results-screen transition separately. Do not assert completion from elapsed time or PFIS counts. Main and the established paused multiplayer route remain unchanged.
