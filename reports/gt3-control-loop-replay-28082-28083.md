# GT3 control-loop replay checkpoint (2026-11-28)

This is an **offline** replay of the recorded original-game 28082/28083 PFIM trace. The original live trial reached I.LINK settings on both consoles with node count two, but no genuine PFIS frames were observed. The replay is not a fresh live game session.

The captured stream contains 3,102 PFIM requests, including 3,100 occurrences of the same eight-byte session-key announcement (0x240, 0) and two resets. Both the transparent baseline and the revised opt-in dispatcher were run on the same complete request sequence, draining completions and callbacks after every request.

| Metric | Transparent forwarding | Experimental observed-key coalescing |
|---|---:|---:|
| Peer A RPC completions | 1555 | 1555 |
| Peer B RPC completions | 1547 | 1547 |
| PFWE MESSAGE callbacks | 3100 | 4 |
| PFWE RESET callbacks | 2 | 2 |
| PFWE STATUS callbacks (including initial topology) | 6 | 6 |
| Final topology generation | 2 | 2 |

The opt-in policy coalesces only the observed unchanged key announcement, independently per source and topology generation. Changed keys and other control messages are forwarded normally. This is a hypothesis about how to avoid the recorded host-induced feedback loop, not confirmed retail protocol semantics. The default dispatcher behavior is unchanged.

Two other defects were addressed: the mailbox host now clears its *unsent* callback queues on a bus-generation reset, preserving guest-owned published event state; the full resident host defers callback publication until every guest worker is ready, while continuing to service PFIM calls. A synthetic 100-frame sequential PFIS exchange remained correct with the new forwarding policy.

Local tests: five isolated policy tests and five dispatcher/mailbox integration tests passed. Local copies of the three exercised production modules matched the committed Git blob hashes. The full resident wrapper readiness test is committed but not independently executed in a full branch checkout. Current branch CI is not verified; no new completed workflow run was returned. A proposed fresh two-emulator dispatcher run could not launch through the available streaming execution facility, so the revised policy has no new live gameplay evidence.

Remaining release gates: original-game PFIS traffic, connected race, safe lifecycle/teardown, normal menu reentry, verified branch CI. GT3 remains experimental and is not enabled in the production registry. No proprietary game or BIOS files were committed.
