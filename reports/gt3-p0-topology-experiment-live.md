# P0 issue #15 — selective early topology STATUS: live negative result and native-role correction

2026-11-28. Research-only candidate; **NOT a fix**; zero qualifying first-attempt cold sessions. Follow-up to the reproducible baseline report and the initial topology ordering capture.

## Experimental change

The baseline `_LateWorkerHost` waits for all native workers before publishing any PFWE callback. The tested harness selectively allowed only an already-queued, generation-zero STATUS to publish to its own ready worker before the second worker was ready, without changing control-message policy, reset rules or any native game inputs. This was a runtime harness monkeypatch with the same predicate as the opt-in source experiment; it is **not** a live trial of the default production path or a new guest adapter. The opt-in source parameter `early_topology_status` defaults false; `FullResidentHost` does not enable it.

## Fresh stock live trial

Original GT3 USA 1.10 ISO SHA-256 0946bb943a766d0afe057fbff5aa96132b16a797f3e3edc985a3b6d2f3afee0e. PCSX2 2.9.129 stock Linux executable, two independent owned disposable profiles, native Linux PINE Unix sockets, Xvfb. Owner-thread driver and traced memory mailbox; no forced game-state advancement. Both paused on Arcade before resident attachment; verified READY TO RESUME and normal F8 resume. Game menus operated with normal keyboard inputs. Trace clocks relative to harness start.

| Relative second | Observed event |
| ---: | --- |
| 203.052 | Both native pages `ar/connect` |
| 203.194 | Peer 1 worker ready and first actual PFIM |
| 203.196 | Peer 1 native STATUS callback published |
| 203.207 | Peer 0 worker ready and first PFIM |
| 203.210 | Peer 0 STATUS published; peer 1 STATUS mailbox retired |
| 203.221 | Peer 0 STATUS mailbox retired |
| 203.602 | Both guests submit genuine PFIM reset 0x40000000 |
| 203.854 | Both return to `ar/top` |

STATUS publication **and observed mailbox retirement precede the recorded reset calls**, but not necessarily the first native topology check. Neither marker proves that updateTopology saw initialized status when called. The selective early-STATUS change therefore did **not** resolve first entry.

Ordinary second entry reached i.LINK role settings and later displayed one console on course selection while the other showed `ar/wait_other`. This is **not by itself a role-negotiation defect**. The native reference `T014_arcade_ilink_sync.cpp` calls `runWaitSyncPage` on the non-selecting console until the selecting console finishes its course/car/class options and the active-group barrier. During the apparent split we observed native peer 0 `ar/wait_other` and peer 1 `ar/select_course`, with validated native control queue snapshots: peer 0 local had repeated key plus barrier `0x33`, peer 1 local key and remote `0x33`; one peer's race setup was deliberately pending. Upon normal controller confirmation of Super Speedway, Class C, Altezza RS200, Automatic and Racing at the selecting console, both entered actual linked on-track gameplay, one with the driver HUD and the other rendering a spectator view. The native wait was expected, not a failed negotiation in this trial.

A later live status checkpoint from the same cohort recorded both native workers ready, generation 2, **3,094 PFIS completions on peer 0 and 3,093 on peer 1**, zero failure/future/cancelled PFIS replies, and zero RPC timeouts. This verifies active frame exchange; it is not a completed race, Compete/Compete verification or first-attempt connection qualification. Clean shutdown: both guest processes exit 0, no forced slots, no transport release error, cleanup_failed false and no unsafe native arena hot free. Candidate remains excluded from production behavior.

## Code / regression

Added **opt-in only** `_LateWorkerHost.early_topology_status=False`, with a narrow local-ready/generation-zero/STATUS-only predicate, and four new unit tests for disabled default, allowed initial status, actual host mailbox publication, and no later-generation bypass. Archived source checkout locally passed **695 passed, 9 skipped, 156 subtests passed**. This suite applies to the inspected extracted source plus the opt-in candidate, not exact PH-08 HEAD. No stock gameplay claim from offline tests. The live harness applied an equivalent monkeypatch, not this newly committed constructor parameter.

## Revised next research gate

The initial PFIM hook starts the native callback worker, but `runConnectPage` calls `sendKey`, reads native status and calls `updateTopology` in immediate succession. A STATUS callback can be published and retired after that first topology read, even if the subsequent reset request appears later because the page transitions out. **Direct read-only evidence of the first native topology observation is missing.** Next instrument exact current native status snapshot (nodeCount, nodeMask, ownSlot, phase) before/after the first PFIM and native topology check, tied to its guest-frame counter. Investigate an earlier verified guest-worker readiness boundary that preserves original behavior and avoids direct guest status writes, fake messages or unbounded waits. Avoid selecting a corrective hook location until this ordering is demonstrated. Retain first-attempt gate; revise the 'asymmetric role' task to distinguish native leader-selection wait from genuine protocol divergence.

Evidence: `GT3-P0-topology-experiment-live-evidence.zip` SHA-256 5c3eb11449885b33a9ca302c116f4bc722d371d763c734c078fb712c5c7659bb. Contains trace.jsonl, live.log, screenshot and regression transcript, no original game ISO, BIOS, emulator binaries or memory cards. Live log SHA-256 8560766adb6674e8599b75150dc02547fd1618218712ef88be4a4890c00d201c; trace SHA-256 10da26c306e1644053d79bfa5154621a5c63d2d5248fa4749a353e92cad2d23c. Issue #15 remains open.
