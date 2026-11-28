# PH-08 — Unified protocol architecture

Priority: medium. Based on the PH-07 development handoff fbfe0036d5ddfc084e98862ff6a4eccf1b8d0f8e. Recovery quarantine, managed ownership checks and the post-PFIS membership lock are unchanged.

## P0 release blocker — GT3 initial connection reliability

Maintainer decision (2026-11-28): [issue #15](https://github.com/sector-c/pine-link/issues/15) is an explicit public-release gate. Intermittent native i.LINK entry and asymmetric role confirmation must be investigated, corrected and live-qualified before the upcoming public release. See [PH-06.08 live evidence](../reports/gt3-ph06-role-and-observer-live.md). Manual retries, successful staging, isolated successful gameplay and passing offline regression alone do not close this gate. Root cause remains unproven; quiet-link advisory is not automatic recovery. Proposed initial qualification includes 20 consecutive independent cold-session successes with ordinary inputs, varied peer order and Compete/Broadcast roles, repeatable cancel/reentry, full regression and live qualification of the actual supported release path. Keep existing managed ownership, quarantine and post-PFIS locks. This blocker is separate from deferred hot-swapping and does not require redesigning the common hub contract.

## Architecture direction

Follow the [adaptive eight-port hub decision](adaptive-hub-architecture.md): eight shared discovery slots, protocol-driven session capacity, no fixed slot-number requirement for pairs, and no interference from surplus or incompatible detected endpoints. Retain one selected protocol and one active multiplayer cohort for now. Multiple simultaneous pairs or games are deferred, not a migration requirement. The aggregate lease budget remains deliberate at this stage and includes managed staging leases.

## Initial contract

- A trusted engine contract defines bounded owner-thread poll and cleanup-confirming close. The hub already uses that shape; the new SessionDriver typing and validation make it explicit.
- The immutable engine capability catalogue describes session min/max nodes, attachment policy, lifecycle, membership and independent staging. Capabilities are descriptive, not authorization. GT3 managed staging still permits single-node leases; active native cohorts require at least two nodes. Low-level HubManager leases are not necessarily multiplayer sessions.
- Existing profile schemas 1–4 remain valid without modifications. An optional capabilities object is checked exactly, including types, against the engine catalogue and profile capacity before the original strict profile parser runs. It cannot widen capabilities or cause imports. Legacy automatic pair attachment remains confined to the existing supervisor; it does not mean automatic persistent-hub admission.
- GT3 managed admission and Cobra explicit admission consult the common session size contract; existing native gates remain unchanged. The two-console supervisor still refuses automatic GT3 attachment.

| Engine | Active multiplayer nodes | Attachment | Membership |
| --- | --- | --- | --- |
| ee-ring-relay-v1 (TC2/TC3) | 2 | legacy automatic pair | fixed |
| ee-ss2-ring-relay-v1 | 2 | legacy automatic pair | fixed |
| gt3-managed-v1 | 2–8 transport slots | managed only | pre-frame confirmed only |
| system2x6-observe-v1 (Cobra) | 2 | observation-only | fixed |

## Milestones

PH-08.01–06: initial interface, capacity and lifecycle declarations, attachment and membership policy metadata, strict optional declaration validation implemented. Four new tests cover every stock profile, both arcade fingerprints, capability escalation and invalid driver shape; full local regression 695 passed, 9 skipped, 191 subtests passed, 0 failures. Initial targeted test incorrectly assumed the arcade profile catalogue was a dict; corrected to its actual tuple type before final suite. No live emulator trial in this batch.

PH-08.07–09: migrate TC3/TC2 and SS2 to actual bounded persistent session adapters next. The existing legacy supervisor is unchanged except for managed-only capability lookup. Do not run its blocking pair loops directly on the hub owner thread; preserve NodeSession rollback and SS2 uncertainty checks. PH-08.10: Cobra observation already has explicit hub admission; relay remains experimental and unintegrated. PH-08.11: existing mixed-profile arbitration tests remain passing; final cross-engine migration and qualification pending.

No new automatic write paths, no new native reset or hot-join permissions. Main remains unmerged; PH-06 and PH-07 deferred qualification retained.
