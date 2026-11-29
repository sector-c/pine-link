# Native post-frame control expansion and fail-closed containment

## Implementation and reproducibility

Source: 91bd87a6871a5a9179e3ef90dfd9ab9c77088bb2 on research/gt3-post-race-recognition. Seven changed source/test files verified byte-for-byte by Git blob hashes against the live-tested checkout. Local regression: 736 passed, 9 skipped, 195 subtests passed. Experimental flag --experimental-post-frame-control; ordinary membership/PFIS gates unchanged.

The detached preview requires a paused native Arcade boundary, an actual reset after each retained peer's last PFIS generation, empty host work, exact original topology and retired lane publication proof. The control-only commit preserves surviving GUIDs and monotonic lane IDs, records removed peers, and introduces a new generation with RESET/STATUS. Acknowledgement requires actual new STATUS publications, event consumption, exact native topology readback, preserved workers and advancing heartbeats. PFIS headers and traffic counts must remain unchanged. New PFIS is prohibited even after acknowledgement. Unexpected reset, stale completion, invalid lease, or acknowledgement timeout fails closed. Same-batch reset cannot publish an already-completed old-generation success; an explicit pending cancellation can still be published.

## Native trial, 2026-11-29

Stock Linux PCSX2 2.9.129, USA GT3 1.10 CRC 8AA991B0, disposable independent profiles, local Unix PINE sockets, Xvfb/software rendering; four CPU/4 GiB cgroup.

- Two original peers negotiated driver/spectator and exchanged 485 successful PFIS frames each (970 total); no observed frame errors or timeouts.
- Native Start cancellation, not normal finish. Native menu backout advanced bus generation 0 to 3. Paused Arcade audit: sequences 486/486, topology 2/mask 3, no host work; both retained PFIM lanes matched published replies and both PFIS lanes were cleared. Publication was not treated as consumption.
- Third independently staged node received new GUID PINE0009. Read-only preview retained PFIM/PFIS IDs 1739/485 and 1155/485 for PINE0001/PINE0002. The preview did not authorize a live swap.
- Explicit control-only transition replaced the cohort in session 3, generation 4. The launcher logged POST-FRAME CONTROL ACKNOWLEDGED; PFIS STILL LOCKED after all three native readback checks passed (expected count 3/mask 7 and per-peer GUID bytes, new STATUS publication, cleared event, worker heartbeat advancement and unchanged old frame lane). Individual raw ACK bytes were not separately captured; the acknowledgement is established by the log and the exact committed checks.
- Subsequent native traffic triggered the combined PFIS-or-unexpected-RESET guard. The precise request type is not distinguishable in this log. All three owned emulator processes exited, session ended, hub remained responsive and launcher subsequently quit with exit 0. Zero cgroup OOM kills.

## Qualification boundary

Live 2->3 control acknowledgement and live fail-closed containment are proven for this trial. Simulated contraction/reorder, stale request rejection, cancellation and timeout disposal pass regression. A playable race with replacement membership, repeated 2->3->2 native migration, separate classification of the post-ACK fault, and normal-finish recognition remain unqualified. No automatic membership unlock, release-default enablement, main merge, or issue #15 acceptance-counter increment.

Evidence archive: GT3-post-frame-control-expansion-evidence.zip, 5,108,106 bytes, SHA256 4500ccee66b143a41d85626c890e7fa12423e39457dbc6af2a0ae79dbbe6e095. Contains source, logs, screenshots, regression output and hashes, no BIOS, game image, emulator binary or memory card.
