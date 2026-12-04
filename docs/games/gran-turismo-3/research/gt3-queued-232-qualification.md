# PH-06.02 queued membership: native live qualification

**Result: PASS**, 2026-11-28. GT3 USA v1.10 original revision, three independently launched disposable Linux PCSX2 emulators, one persistent PiNE.LINK hub/session.

The **new** one-shot queued API was tested, not only the existing manual resize. The first request targeted 2 → 3; its first service returned `waiting` while menu evidence was not yet stable. After both original consoles were paused with the native i.LINK-arming page and actual PFIM drain verified, the queue produced `awaiting_ack` and performed the native 2 → 3 rebind and lease transfer. The third console then entered i.LINK using normal controller input; all three native workers acknowledged topology 3. The hub session and original two process/lease identities remained the same.

After all three consoles performed PFIM 2/2 and no PFIS frame exchange, all three were paused again at the native-drained link-arming boundary. A second one-shot request performed 3 → 2; it entered `awaiting_ack`, terminated the retired third VM and released its lease, and both survivors acknowledged topology 2. The hub stayed alive without cleanup failure. After explicit termination all owned emulator processes had exited, Xvfb instances exited 0. Emulator terminations were forced (-9), not graceful.

## Verified markers

- `QUEUED_GROW_INITIAL` = `waiting`; no early native resize.
- `EARLY_NATIVE_DRAIN_SUCCESS` = native PFIM retired on the original two-member cohort.
- `QUEUED_GROW_SERVICE` = `awaiting_ack`; `GROW_COMMIT 3 same_session True old_tokens_stable True`.
- `GROW_ACKNOWLEDGED True` and `QUEUED_GROW_ACK_STATE` = `acknowledged`.
- `SHRINK_NATIVE_DRAIN_SUCCESS 1` after every peer's PFIM requests/completions 2/2 and PFIS 0.
- `QUEUED_SHRINK_SERVICE` = `awaiting_ack`; `SHRINK_COMMIT 2 same_session True third_exited -9`.
- `SHRINK_ACKNOWLEDGED True nodes 2 survivor_pids True` and queued status `acknowledged`.
- `FULL_232_RESULT True True`; `HUB_STILL_OPEN True False`; `FINAL True [-9,-9,-9,0,0,0]`.

## Artifacts

The test directory contains `run.log`, `verification.json`, and screenshots `arcade-running.png`, `early-paused.png`, `growth-result.png`, `shrink-result.png`. The reconstructed Linux regression log `PH06-queued-admission-regression.log` records **475/475 passing tests**. The GitHub source commit is `f588c47b13d4b71dc1611d3d72982bb9548cf398`.

## Not qualified

This tests the **queued Python API** in the real hub, not the interactive CLI command through stdin on physical hardware. The player/staged VM still had to be launched and manually navigated/paused. Automatic player discovery and staging, post-race membership changes, mid-race hot-plug, a complete race and results cycle, graceful shutdown/reentry, repeatability under transport loss and native Windows behavior remain separate milestones. No automatic changes are performed without the operator's explicit, single-use advance confirmation.