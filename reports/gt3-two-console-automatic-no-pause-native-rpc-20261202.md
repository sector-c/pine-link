# GT3 automatic no-pause dual-console host qualification (December 2, 2026)

## Verified live outcome, original GT3 USA v1.10, stock PCSX2 2.9.129
Fresh disposable, individually owned two-PCSX2 experiment using supplied pine-link-main(15).zip, private original GT3 ISO, the research cold-boot gate and guest-owned 13-site hook installer. No pause commands and no original-hook PINE writes during execution.

The first run (v4) passed CORE initialization, owner-matched PINE identity, two stable original driver samples, both uploaded/armed native EE adapters, and host attach. It faulted at approximately 53s while the guest installer was transitioning: `original/native 13-hook inventory differs`. Both later guest status words read **2**. The host retired without sending native RPC traffic and terminated the owned processes.

The second clean run (v5), using the same code except for additional host mismatch diagnostics and new disposable profiles, passed the initial and per-poll native hook inventory checks. Its final log:
- both guest statuses `[2,2]`;
- both native EE workers ready;
- **4 original PFIM requests / 4 completions** (2 each);
- **7 callbacks published**, of which host-observed consumption acknowledgements were 4 for console 0 and 3 for console 1;
- topology generation 2, zero original PFIS requests;
- zero host-reported faults;
- both owned emulator processes terminated and reaped before the host closed.

Both GUI captures still showed the Arcade I.LINK Battle *highlighted* option; no Compete page, race HUD or successful race launch was verified. Do not interpret native PFIM traffic as a complete link negotiation.

## Root cause hypothesis and research-only hardening
The host previously read STATUS then fetched all 13 original-hook words in separate PINE messages. During the guest installer, STATUS could progress `0 -> 1 -> 2` between those two reads. A partially changed hook inventory might be rejected as corrupt status-0 data. This is consistent with the v4 fault at the link transition and v5 timing-dependent pass, but is **not proved** for v4 because its uninstrumented error omitted the mismatched addresses.

In the local supplied checkout, `research/gt3/auto_reserved_host.py` was amended **without relaxing stable-state validation**:
- If status was zero and its hook inventory is inconsistent, reread status; on status 1, defer all RPC host publication; on status 2, take a new complete hook inventory and require every word to equal the proposed value.
- Always confirm status after a matching inventory; if 0 changes to 1/2 during the check, defer until next poll.
- Keep refusing stable status-2 corruption, changed/invalid statuses, wrong CORE gate, changed early binding, stale epoch, missing process ownership or mismatched uploaded code.
- Do not publish mailbox callbacks during a reported in-progress guest installation.
- Include exact mismatched hook addresses and values in rejection diagnostics.

Three new synthetic tests cover 0->1 transition, 0->2 transition and stable status-2 corruption. Focused `unittest` suite: **27 passed**, including the existing automatic installer and permanent gate tests. The new guard **has not itself completed a separate independent live validation run after modification**. The v5 success is evidence for the existing path, not for the new race guard.

## Remaining gates
To claim an actual GT3 race using automatic no-pause installation, the next run must first capture both visible **Compete** screens, control/menu key acceptance, native PFIM phase progression, synchronized PFIS request/reply traffic, and race HUDs. A full results screen and clean high-rate race remain additional tests. Investigate the v4 hook inventory race with in-situ mismatch diagnostics and ensure the host's bounded transaction/polling behavior holds across first activation.

The working main relay and ordinary opt-in paused GT3 route were NOT modified. The local test runner, modified research host, regression tests, original event logs and GUI screenshots are saved separately in the downloadable experiment evidence archive.

## Third live run: concurrent selection and second entry attempt (v6)

A new pair of owned stock PCSX2 processes was launched with the locally hardened status/inventory verifier. Both drivers admitted, staged and attached; simultaneous first I.LINK selections activated both guest installers, with 13-hook status `2/2`, both workers ready, **4/4 PFIM requests completed, 10 callback publications**, no host faults. Both screens continued displaying the Arcade I.LINK Battle option.

At approximately t=91s, **a second controller Cross input was issued to each emulator while the host remained attached**. This produced a markedly different native-link response:

- t=93.066s: 22 submitted/completed requests, 28 callbacks.
- t=95.078s: 105/105 requests/completions, 111 callbacks.
- t=97.079s: 218/218, 224 callbacks.
- t=99.452s final checkpoint: **354/354 requests/completions**, **360 callbacks**, **201 PFIM requests in guest A, 153 in guest B**, no PFIS requests, no host-reported fault.
- Both guest installers remained in status `2`; two worker-ready states remained true.
- Final callback acknowledgement totals were 155 (A) and 203 (B). Both peers had an active PFWE callback with an observed ack age under 20ms; these are **in-flight** not a confirmed shutdown backlog.
- Both owned emulators were terminated and reaped before the host closed.

GUI screenshots taken at the second selection show a black/transition frame; they **do not establish the Compete page or a race HUD**. Sustained original PFIM calls clearly began, but original PFIS remained zero. This test strongly suggests the first game-menu selection completes native worker installation and a second selection, after worker-readiness, is necessary to begin real link negotiation in the current implementation. This is a *hypothesis*, not yet a proven mandatory UX contract.

The revised local verifier's new transition/corruption regressions passed; the focused suite of 27 tests was green. The live v6 run also had no reported hook-inventory fault, but it is not evidence of all races/race-results working.
