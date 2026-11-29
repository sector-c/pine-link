# Live GT3 role-aware result observation and native post-frame reset

2026-11-29 UTC. Two fresh stock Linux PCSX2 2.9.129 pairs, GT3 USA 1.10, original ISO, actual managed launcher with --experimental-first-pfim-topology --observe-results. Independent disposable profiles, private local sockets, Xvfb software rendering. Native controller inputs only for race/menu progression. No production configuration change or post-PFIS resize attempted. Trial A used result-observer correction 80f78c54 (documentation parent dea3bf1); trial B used the exact locally tested seven changed blobs in 1da42a957effe1666e05e62f7e8f9bd680fd1bac. Both first i.LINK entries reached settings without reset/reentry, but trial A required repeated confirmation inputs; no strict issue #15 increment claimed.

## Trial A: driver/driver then native reset and driver/spectator reentry

Both registered native result objects observed with role flag 0, view 0, wait/end timers 20.0, board clock 0.0, threshold 7.2399998; both automatic race-object candidates, no rejection. Normal driver input, then cancellation (not finish). 2234/2234 successful PFIS at cancellation, no errors or timeouts. Paused audits:

| Menu | Gen | Host idle | Guest drained | Sequence A/B | Lane states A/B |
| --- | --- | --- | --- | --- | --- |
| Course/course | 0 | no | yes | 2235/2235 | (0,0,0)/(0,0,0) |
| Role/role | 1 | yes | no | 2235/2235 | (1,0,1)/(1,0,0) |
| Arcade/Arcade | 3 | yes | no | 2235/2235 | (1,0,0)/(1,0,0) |

Triangle native menu exits triggered PFIM RESET and STATUS callback generation changes. No host-forced reset or clearing of guest state. Native topology (2,3) retained on both, session 3 unchanged. Same original pair reentered i.LINK and started genuine driver/spectator race at generation 3. Driver result registered, role 0, view 0; spectator role 1, view 0, null result pointer. The older monitor rejected spectator and suppressed aggregate progress. Last retained checkpoint 3955/3954 successful PFIS completions across races (7909), zero failure/future/cancelled replies and RPC timeouts, one outstanding request at sample, one stale asynchronous callback discarded across reset. Both VMs gone after quit, launcher exit 0.

## Native spectator path correction

Original executable branch verified: nonzero view or role zero bypasses broadcast-only path; role one with view zero selects null registration and the native registration routine skips result start on null. 49/49 original CORE anchors matched. Typed SpectatorObservation avoids touching uninitialized timer fields on that exact path. Unexpected registered pointer rejected on that path; all other qualified views require actual registration. Monitor retains per-peer spectator classification, requires at least one registered participant and stable type/object/role/view for quiet continuation. No inference of completion or membership permission.

Expanded paused read-only audit records every peer's frame FIFO sequence numbers, pending RPC/outstanding/completion/callback counts, active lanes, held first PFIM and publication-history match. A publication match is not a proof of guest consumption. Existing host-idle, pristine and membership policy are unchanged.

## Trial B: exact committed build, detailed drain evidence

Fresh driver/spectator pair reached native race. Automatic ResultProgress state race-object-candidate, peers (race-object-candidate, spectator-no-result), completed false, membership_locked true, no rejections. Manual probe verified driver initialized timers and spectator typed observation with no timer read. Remained valid after normal driving. Attempted a full finish, but repeated banked-turn barrier recoveries left the driver on lap one, so explicitly cancelled via native Start rather than fabricating completion.

Final 9383/9383 successful PFIS completions (18,766), zero failure/future/cancelled replies or RPC timeouts. Paused detailed checkpoints:

| Boundary | Gen | Residual frames (total copies) | Pending RPC / outstanding / completions | Host callbacks | Guest lanes |
| --- | --- | ---: | --- | ---: | --- |
| Course/waiting | 0 | 4 (sequence 9383 in each sender FIFO on each peer) | 0 / 0 / 0 | 0 | both clear |
| Role/role | 1 | 0 | 0 / 0 / 0 | 1 | peer 0 event retained; peer 1 published PFIM retained |
| Arcade/Arcade | 3 | 0 | 0 / 0 / 0 | 0 | both published PFIM retained; PFIS clear |

At Arcade, host_idle true, guest_drained false, native sequence remained 9384 on both, topology still (2,3). Both retained PFIM headers matched host publication history; old-generation frame queues and callbacks empty. The normal native reset path clears the last pipelined frame copies; no need to manually discard them. Live proof of post-cancellation natural host drain, not normal-finish drain or safe native rebind. Both VMs gone after quit, launcher exit 0; individual emulator exit codes not captured. No OOM kills observed.

## Verification and limits

41 focused tests passed; full local suite 718 passed, 9 skipped, 195 subtests; all seven committed Python blobs matched tested hashes. Original CORE digest fdcea2aa43231873592adee0fb96499f2e40979e0269191af1eafcf95da12b0b. Evidence archive GT3-role-registration-native-reset-drain-evidence.zip SHA256 91c1affd1388ac5817c17a0d309e9f47934251351828a1ec31bb32ca7a1fddaf (both raw launcher logs, sequential native screenshots, patch, verification, emulator logs, input helpers; no proprietary runtime assets). No complete input-event log. Aggregate last retained checkpoints across sessions 26,675 PFIS completions; not a single continuous race.

Next: capture actual normal-finish driver result flags and native END event with this observer, distinguish real finish from cancellation on all roles, verify drain after finish and design a separate native-used transition that acknowledges new membership while retaining request history and guarding stale PFIS. Do not clear the frame-history latch or reuse pre-PFIS gate without qualification. 2->3->2 post-race migration and old-generation rejection live qualification remain open. Prior full native driver/spectator finish and repeat-race evidence remains valid; no new full finish in these trials. Historical nine timer rejections exact field and peer still unknown. Keep candidate opt-in and issue #15 open.