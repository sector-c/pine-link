# GT3 race lifecycle integration checkpoint — 2026-12-02

## Decision

Retain the existing owner-managed, pause-gated PINE-only GT3 route already in main. Begin integration of the live-race findings with conservative read-only race lifecycle tracking. Do not switch the default route to the experimental automatic no-pause installer, change membership admission, or claim a verified race finish. The automatic bootstrap research remains in PR #81.

## Latest live evidence (pause-gated comparison)

Original GT3 USA v1.10; two isolated stock PCSX2 2.9.129 instances. The supplied archive is `gt3-super-speedway-live-attempt-20261202.zip`; final host counters are in `hub.log` and the runner teardown in `runner.jsonl`. Both workers were ready and the owned runner exited with hub_exit=0.

| Counter | Peer 1 | Peer 2 |
|---|---:|---:|
| PFIM completions | 1403 | 1902 |
| PFIS completions | 5546 | 5545 |
| PFIS failure/future/cancelled replies | 0 | 0 |

Total native RPC requests/completions: 14396/14396. Final RaceCycleStatus: frame-history, completed_verified=False, same_cohort_return=False, session_generation=2. One console reached the two-lap Super Speedway HUD and was driven; the other displayed a presentation/broadcast-style view, so simultaneous competing cars and remote movement were not verified. Neither lap completion nor the genuine results screen was demonstrated. Clean owned-process shutdown is not proof of a clean post-race game transition.

Software rendering and a three-second startup stagger improved the disposable Linux test environment; these are harness observations, not production emulator configuration changes.

## Change in this integration

The existing RaceCycleTracker could forget discontinuity evidence: after a topology change it invalidated a single sample, then potentially classified later stable menu samples as a same-cohort return. It also discarded sample freshness on invalidation and could retain a previous result candidate into a later race.

The read-only tracker now rejects post-frame topology discontinuities and regressing frame counters for the lifetime of that tracker, retains sample freshness across invalidation, rejects nonfinite sample timestamps and malformed error counters, and clears result candidates when frame activity resumes from a returned menu. Pre-frame topology establishment still works. No native transport, guest patch, process ownership or membership admission behavior is changed. completed_verified remains false; synthetic ResultLinkBattle observations remain diagnostic.

## Local tests

Against the supplied main(17) checkout, the unchanged original lifecycle source and tests match the current main Git blob IDs. The updated source and tests were uploaded byte-for-byte from the tested changes. Six new regressions cover topology changes before/after PFIS, frame counter regressions, cached samples after invalidation, stale result candidates and invalid timestamps.

- Focused race lifecycle, phase, monitor and hub staging tests: 49 passed.
- Fresh extracted checkout, before: 611 tests, 8 existing errors.
- Same checkout, with only the lifecycle source/test changes: 617 tests, same 8 errors, no new failures.

The eight pre-existing errors are six legacy test import errors (callback retirement, managed multinode, PFWE acknowledgement evidence, private profile, startup, startup phase) and two existing direct/native hub lifecycle test errors. This is not a claim of a fully green repository or a full CI run against every subsequent main commit.

## Release gates still open

1. Confirm both consoles are actual competitors with distinguishable cars and observe synchronized remote movement.
2. Complete both laps and observe real results/finish screens, then return to a stable menu on the same owned cohort.
3. Observe a second race on that cohort, without treating an aborted race/menu return as a completed race. Preserve per-peer frame completions and fault counters throughout.
4. Recover and independently qualify the complete later guest-installed no-pause bootstrap and runner before proposing production activation.

No original media, BIOS, screenshots or unsafe historical patches are added to this integration. Existing pause-gated startup and default configuration remain unchanged.

## Follow-up continuity and drain checks

Host topology and PFIS counter high-water marks are now observed independently of menu sampling. A transient menu failure cannot hide a frame-counter reset, a topology change followed by restoration, or the first observed frame history. A stable menu cannot qualify as a same-cohort return while any peer's PFIS request count exceeds its published completion count. Cached menu samples cannot count toward return stability merely because the outstanding reply has since been published. Published completions are host-side evidence only; they do not prove guest consumption or race finish.

Four additional regression tests exercise those cases. The shared phase fixture supplies the real host's completion-counter field. Focused tests: **53 passed**. Combined GT3/hub discovery on the same supplied checkout: **621 tests, same eight baseline errors, no new failures** (baseline 611). GitHub source/test blobs match the tested local blobs: lifecycle `864bb87d4cd1be9d885e36ba6acc663ef423ff31`, phase fixture `f8393244cdbec3f9c1d780013d1fc124f82e4383`, lifecycle tests `47f25e672e10450b1a27dae11cf7950ee1034c3c`.

No new live race or actual results-screen transition was performed in this follow-up. The no-pause installer remains separate, and the existing fixed-cohort transport and membership controls remain unchanged.
