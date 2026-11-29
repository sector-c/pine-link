# GT3 native full-race finish and same-session post-finish reentry

2026-11-29 UTC. Stock Linux PCSX2 2.9.129, original GT3 USA 1.10, frozen supplied source archive b246a7e, actual `pine_link.py --gt3-hub --disposable --experimental-first-pfim-topology --observe-results`. Fresh copies of separate disposable profiles, private local sockets, Xvfb software rendering, 100% requested speed. No runtime code changes, guest race-state writes, save states or fabricated frames. Ordinary XTest controller keyboard inputs. Fresh owned emulator processes 3227/3250, launcher 3215, resident session 3. Both reached native i.LINK settings on first entry, gate ready releases 2, gate timeouts 0, generation zero. Repeated role selection and confirmation inputs required; negotiated Compete/Broadcast, not two independent drivers. No strict P0 acceptance increment.

## Native finish

Super Speedway, Class C, Altezza RS200(J), automatic, Racing. Ordinary acceleration, steering, braking and reversing; accidental pit entry during lap 1 triggered native AUTO DRIVE. Several barrier collisions/reversing prolonged lap 2. Sampled driver emulation speeds roughly 45–84%, not actual accelerated throughput. Spectator continued showing the same car. Native FINISH captured; first lap 1:39.541, second lap 2:57.806, official RACE RESULTS table 4:37.347. The spectator continued its camera view rather than showing an independently verified results table. No two-driver result agreement claim.

## Post-finish transition

Cross did not dismiss the results board during the observed interval. Native Start returned the driver to course selection and spectator to Waiting. No restart or reset. Ordinary course/class/car/transmission/setting selection reached the second native grid and renewed PFIS exchange in the same resident session and generation. No post-PFIS membership changes attempted or unlocked.

| Checkpoint | Peer 0 PFIS completions | Peer 1 PFIS completions |
| --- | ---: | ---: |
| First retained official results | 17837 | 17838 |
| Post-results course selection / waiting | 18869 | 18870 |
| Final active second-race checkpoint | 19200 | 19202 |

38,402 final total across both race entries, all retained failure/future/cancelled counters and RPC timeouts zero, both workers ready, generation zero. Normal quit returned launcher exit code 0; both emulator processes disappeared and both logs reported EGL unload and host memory release. Individual emulator exit codes not captured, zero OOM kills.

## Diagnostic gap and limits

Nine manual result probes returned invalid result timer, including during the visible official results board. Observer is driver-view-only and currently validates all four candidate floats within [-120,120]. A mixed-role cohort may also reject spectator state. Exact offending field and peer not retained; neither timer bound nor spectator incompatibility proven causal. Automatic result_progress remained None and completed=False; observer refused on return without fresh frame exchange. Native course/waiting return classified frame-history-unresolved. Positive full driver/spectator finish and post-finish same-session repeat-race proof; automatic completion detection, two-driver finish/results agreement, achieved accelerated throughput and post-PFIS resize remain unqualified. Preserve membership lock, opt-in gate and open Issue #15.

Evidence archive GT3-full-race-finish-reentry-evidence.zip SHA-256 f5d52587a20af11c1087e25d935bdbc2ffffdd8b50f589bb774fc286ca858fa2. Raw launcher and emulator logs, native screenshots, helper scripts, source/runtime hashes and cleanup evidence. No game or BIOS binaries, memory cards or proprietary dumps. No complete timestamped input-event log; screen pairs are sequential captures.
