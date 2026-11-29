# GT3 speed and normal-finish testbench

Status: prepared, no new live execution yet. Parent candidate f97e3d85524562ea459f076c309a8c8be2d68f43. Keep Issue #15 separate; accelerated and adverse trials do not satisfy its normal-speed cold-start acceptance gate.

## Live fixture

Stock Linux PCSX2 2.9.129, original GT3 USA 1.10 (PBPX-95503 / 8AA991B0 / 1.10), two separately configured disposable data directories, owned BIOS and game image, local private PINE sockets, distinct normal controller mappings. Record actual emulator version, OS, CPU, renderer, input delivery and observed emulation rate. Set PCSX2 normal-speed and turbo settings using its own UI; no guest memory or race-result edits, save states, fabricated frames or timeout changes. From the repository root:

```sh
python -u pine_link.py --gt3-hub \
  --pcsx2 ./emulators/pcsx2/AppRun \
  --iso ./games/GT3-USA-1.10.iso \
  --profiles ./profiles/gt3-a ./profiles/gt3-b \
  --disposable --experimental-first-pfim-topology --observe-results
```

Paths are examples relative to the working directory, not included assets. Use a new independent pair of disposable profiles per cold trial. Record a full timestamped terminal transcript and native screen evidence. Use launch 1, launch 2; navigate each to Arcade and pause via the emulator control; autostage 1 CONFIRM, autostage 2 CONFIRM, connect 1 2. Wait for READY TO RESUME before resuming. Enter i.LINK normally at 100%, select Compete on both before confirming either. Record any repeated input. Use Super Speedway (two laps), Class C, automatic transmission, distinct cars. A controller operator must actually steer and finish both cars; speedup alone will not drive them.

## Matrix (all initially not run)

| ID | Requested rate A/B during racing | Roles | Purpose |
| --- | --- | --- | --- |
| S01 | 100/100% | Compete/Compete | Normal complete race and matching results |
| S02 | 150/150% | Compete/Compete | Moderate acceleration |
| S03 | 200/200% | Compete/Compete | Accelerated full race |
| S04 | 300/300% | Compete/Compete | Higher throughput stress |
| S05 | 100/200% | Compete/Compete | Asymmetric pacing |
| S06 | 200/100% | Compete/Compete | Reverse asymmetry |
| S07 | 200/200% | Compete/Broadcast | Spectator transition |
| S08 | 100/100% | Compete/Compete | Return to nominal speed, repeat race after finish |

Start each rate trial only after both driver HUDs appear (one driver and one spectator for S07); change rates via ordinary emulator controls. Record when both settings actually take effect. Record actual speed with PCSX2 OSD, not configured percentages alone. Sample status every 10 wall seconds and at grid, first lap, first goal, second goal, results, return to menu, next grid. Collect per-peer PFIS submitted/completed/error counters, RPC timeouts, worker health, generation, gate metrics, host CPU and elapsed wall/game time. Use result-probe during frame exchange near finish and on result screens; candidates are diagnostics, never proof of completion.

Compare both drivers' lap counters, race positions, observed finish order and official result tables, allowing ordinary sequential screenshot skew. Verify independent controls; record contact/collision observations separately. Confirm finish through original UI on both, then return to course selection/Arcade and enter a second race without restarting the hub. Preserve normal membership lock after PFIS. At most issue read-only check for a proposed membership change; do not force resize or reset in a finished-race cohort. Normal quit and owned-process exit evidence required. If a test stalls, preserve failure and stop through the normal launcher; never alter timers or reissue failed frame requests.

## Offline bench

`python -m unittest -v tests.test_gt3_speed_bench`

Actual RpcBus class, synthetic frames, virtual wall-clock time in 1 ms steps. Six paced 600-frame-per-peer cases with 7 ms phase offset, distinct payload sequence checks, maximum FIFO occupancy and completion waits. Missing-peer 3-second timeout and pending reset cancellation separately checked. This isolates host-model backpressure only; no PINE socket, emulator, menu, hardware or race-result verification. 60 Hz nominal scheduling assumption is not a measured GT3 RPC rate. The faster peer may be limited by the slower one.

## Acceptance

All attempts including failure/inconclusive retained. Record configured and actual speed separately. Complete race/results and same-cohort second race require native UI proof; no pass based on counters alone. Compare achieved wall-time improvement to S01, and report any frame divergence, reset, missed handshake, or timeout. Keep P0 gate, runtime flags and release scope unchanged.
