# Post-ACK GT3 control-epoch fault classification (research only)

## Problem

The first live post-PFIS, two-to-three topology replacement successfully received native STATUS acknowledgement at generation 4, then terminated when further native traffic reached a combined terminal guard. The prior report does **not** preserve enough of that final guest request to decide whether it was a new PFIS, an unexpected PFIM RESET, or a changed native state sampled before RPC admission. Do not retrofit an answer onto that historical trace.

## New instrumentation and safety behavior

- `post_frame_faults.py` emits a single `POST_FRAME_FAULT { ... }` line to stderr *before* disposal. Fields include native peer, source, generation, kind, native request ID, selector and/or sampled lane-header words. Payload bytes and user data are excluded.
- The existing mailbox host now performs an **optional bus-specific batch preflight** over every new native PFIM/PFIS request before invoking its control forwarding guard or submitting any request. Ordinary GT3 buses without this method retain their existing behavior.
- The research-only `PostFrameControlBus` rejects a forbidden batch with separate `fresh-PFIS-request`, `native-RESET-request`, or `generation-mismatch` categories, retaining the first fault tuple across its host abandonment. Multiple offenders in the same poll are logged together. PFIS remains prohibited even after native acknowledgement.
- The transition's **earlier native sample check** now records independent reasons: `native-RESET-request-queued` (pending PFIM RESET header), `native-PFIS-request-queued` (pending PFIS header), `PFIS-header-changed`, `PFIS-request-count-changed`, `native-sequence-changed`, or `native-state-active`. A state/sequence change *alone* is not falsely identified as an RPC request.
- The accepted native acknowledgement sets a diagnostic bit on the new control bus, so each failure line records whether acknowledgement was already achieved. Unexpected native activity still throws and disposes the owned cohort; no speculative restart, reset, guest memory clearing or migration retry.

Example **synthetic**, not a captured GT3 live fault:

```text
POST_FRAME_FAULT {"acknowledged":true,"faults":[{"source":"rpc-admission","kind":"native-RESET-request", "peer":0,...},{"source":"rpc-admission","kind":"fresh-PFIS-request","peer":1,...}],"schema":1}
```

## Reproducibility and verification

From the branch checkout: `python -m unittest -v tests.test_gt3_post_frame_faults tests.test_gt3_post_frame_transition tests.test_gt3_relay_faults`. Added integration assertions verify mixed PFIM RESET + PFIS admission is rejected before any guest write and that the pre-poll native header rejection is logged.

Local worktree rebuilt from the user-supplied frozen P0 snapshot `b246a7e...`, with the new classifier and optional mailbox preflight overlaid. **726 tests passed, 9 skipped** (including the eight new classifier tests; no emulator). The classifier module and focused test file are Git-blob identical to the corresponding committed research files. The later post-frame integration tests on the full current research branch were not executable in this container because a full downloadable current source tree and previously extracted PCSX2 runtime are not present; GitHub connector was used to apply those changes directly. Do not call this a full-branch regression or a new native qualification.

## Required live qualification

Run stock PCSX2 2.9.129, original GT3 USA 1.10, separate disposable profiles, `--experimental-first-pfim-topology --experimental-post-frame-control --observe-results`. After ordinary race cancellation, a **genuine** Arcade reset and paused drain audit, stage third node and issue `post-frame-preview 1 2 3` then `post-frame-control 1 2 3 confirm`. Retain complete terminal *stdout and stderr*, the exact `POST-FRAME ACK SAMPLES`, and any `POST_FRAME_FAULT` line. Also record native menu and exact emulator exit status. This is a destructive, research-only control swap; no post-PFIS PFIS is permitted.

**Unresolved:** the actual first post-ACK native request from the previous live trial, safe new frame epoch, normal-finish recognition, repeated live 2→3→2 migration and first-attempt P0 release acceptance. Retired IDs, generation controls and membership lock remain in force. No main merge or public release enablement.
