# Issue #15 — first-entry failure reproduced with publication trace

2026-11-28, local Linux; stock PCSX2 2.9.129, original GT3 USA 1.10. Two independent owned disposable processes 2209/2210, private Unix sockets, Xvfb displays. No new gameplay or transport policy modifications in this trial; tracing is an external owner-thread Launcher harness with ordinary keyboard input from a separate process. Not production CLI qualification.

## Environment restored

User-supplied split archives provided original ISO, AppImage and BIOS; no proprietary binaries committed. ISO SHA-256 0946bb943a766d0afe057fbff5aa96132b16a797f3e3edc985a3b6d2f3afee0e matches earlier evidence. Both detected PBPX-95503 / 8AA991B0 / 1.10. Reconstructed source from older archive and verified overlays rather than direct git clone (container networking unavailable). Critical local runtime hashes match investigation base 16aed72eca5f5be74490498c5c6531eab2947d0e: engines/contract.py b52975dd70fc3987f6d78ab1a67ca95d6ff5a960, engines/ee_rpc_relay.py b610232db7ec5da7f81c99e5f9a9bc4ad2dc7f95, hub/manager.py e53bcc5639a7e4e51669cf79745761ad7e776b6f, hub/gt3_staging.py b3f6a42ddea5189d9fc895495a7e4cb8069b384f, hub/gt3_cli.py a66fd8d17dcac571d888eb19795e874d8d85d71c, hub/gt3_monitor.py bb8d4392e63eb52bdf84ab57f0d38571198aac99, hub/gt3_diagnostics.py f3ffd4b88e5602ef54c35b8d4240839944abcdaf, research/gt3/full_resident_host.py 97466748052beaafe5bc1395707a9694eff01373, research/gt3/mailbox_host.py 333079e0b4424c70b1116b32e52f41aec6d65b35, research/gt3/control_queues.py 743778c64930f8ed6d99b3558c978eb1445dfcbf, research/gt3/resident_nodes.py 1b219446ebf071b2b5132e4ed4061cc4f147d092, pine_go.py c7b7438ce6ce9ddfe2f4e717e0acd40cbc6a7606. Not a verified whole-tree checkout; four PH08 contract tests missing locally. Regression: 691 passed, 9 skipped, 156 subtests passed. Setup-only attempt encountered profile-directory mismatch and exited (1,1); corrected before recorded cohort. Auto-stage expired during boot navigation and was explicitly rearmed while paused; this is not a test of unassisted zero-argument startup.

## Recorded cold cohort

Both consoles paused at original Arcade, staged as leases 1/2 and transferred to resident cohort 3; READY TO RESUME before F8. Native queue inspector found both empty (32 free nodes each). Input preparation initially opened ordinary Single Race difficulty and returned normally to Arcade, before any PFIM/worker activity. Selected i.LINK Battle on both, staggered entry with ordinary keyboard input. No forced native state or replay. Neither reached role settings; both screenshots show return to Arcade. The bounded harness reached its 240s deadline, disposed both with exit codes (0,0), forced_slots=(), transport_release_error=None, cleanup_failed=False.

## Timeline (monotonic seconds since harness start)

| Seconds | Event |
| ---: | --- |
| 160.122 | Both workers unready, initial topology STATUS dequeued into host pending queues; no publication |
| 221.855 | Peer 0 sampled ar/connect, topology watches 0/0 |
| 221.991725 | Peer 0 worker ready |
| 221.993647 | Peer 0 first PFIM key submitted (generation 0) |
| 221.996994 | Peer 0 PFIM completion published; no STATUS published |
| 222.375878 | Peer 0 native reset request; generation 0→1 |
| 222.630967 | Peer 0 sampled ar/top, topology still 0/0 |
| 223.937571 | Peer 1 sampled ar/connect, topology 0/0 |
| 224.037236 | Peer 1 worker ready |
| 224.037657 | Peer 1 first key submitted |
| 224.038929 | First STATUS published (peer 0, generation 1) |
| 224.040330 | Peer 1 PFIM completion published |
| 224.040563 | Peer 1 RESET callback published |
| 224.051623 | Peer 1 STATUS published |
| 224.198 | Both native topology watches 2/3, peer 0 ar/top, peer 1 ar/connect |
| 224.440762 | Peer 1 native reset, generation 1→2 |
| 224.441–224.468 | Further RESET/STATUS publications, observed old-event retirement across generation |
| 224.700960 | Peer 1 sampled ar/top |
| End | Quiet-link advisory, both cleanly disposed |

Peer 0 reset 382.231 ms after first PFIM submission, 1.661358 s before peer 1 readiness and 1.663051 s before first STATUS publication. This confirms the problematic ordering in a failing live run: initial topology is withheld while the first peer completes a native request and resets before the second worker is ready. Native reference runConnectPage checks topology after sending key and exits on missing own slot. However, instruction-level branch execution wasn't traced; causality still requires a controlled intervention. Peer 1 also reset despite topology eventually appearing, so do not assume per-peer readiness alone solves all startup or role failures. Old-event retirement observed on later generation is not proof of native consumption or corruption.

Trace has 58 records, 4 PFIM submissions/replies, 10 dequeues, 7 publications and 5 observed mailbox retirements; last two published callbacks were not observed retired by the trace (retirement observation occurs when host reads event state, not continuously; no inference of non-delivery). No trace overflow; two owner tick gaps over 50ms occurred before link entry. No PFIS or role-barrier traffic. Host-side trace has monotonic timestamps, peer, generation, selector/payload and publication IDs; it does not directly capture queue consumption or exact native branch. Event ID first attached on publication, not submission. Do not claim all planned tracing fields implemented.

## Next experiment

Test the startup readiness gate in isolation, preserving ownership and native RPC semantics. Verify each peer can receive its own initial topology at the correct native boundary before completing the first control call, without injecting game state, allowing traffic to unready guests, or blocking on another peer's readiness. Compare baseline versus a narrowly scoped candidate under both entry orders and ordinary staggered input; verify safe behavior when the second peer never enters. This is an experiment design, not an approved production fix. Separately capture role-barrier failure after startup succeeds. No qualifying cold-session passes; issue #15 remains open.

## Evidence

GT3-P0-first-entry-reproduction-evidence.zip SHA-256 ec58bf63194c3fa1b6627b7ddd0ba5b82602ba815e15fa148803983f8bc38493. live.log SHA-256 bec3495d2373f9dc38219505179a0dd70f7cce4f8f3f18e921f135e7ce6d6f60; trace.jsonl 8c8c7c7eb9a64ee8be186f4701eb52378fd396d4034cf415d855fd778daa2dd0; drive.py f0bb885d545141ca8dcde205e9dd15627869ca2331f200724687a5b33d087b2b. Archive includes actual screenshots, regression output, setup attempt log, local harness and input helper; no game ISO, BIOS or memory cards.

Tracker disposition: runtime-assets blocker cleared; baseline first-entry reproduction achieved; publication tracing partial; root-cause hypothesis strengthened but not confirmed; split-role reproduction/trace, corrective work and qualification remain open.
