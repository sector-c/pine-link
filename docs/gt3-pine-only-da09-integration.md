# PINE-only GT3: DA09 reference and EE mailbox hardening

**Status: live original PINE-only PFIM/PFWE/PFIS multiplayer racing demonstrated; results and safe production lifecycle remain unqualified.**
**Game:** original GT3 USA v1.10 (PBPX-95503, CRC 8AA991B0).
**Constraint:** do not modify an ISO, ship an original game module, replace
`PDI1394.IRX`, or depend on non-stock PCSX2. The DA09 replacement IRX is a
test oracle only. Normal PiNE.LINK main startup is not enabled by this branch.

## 1. Reference from actual DA09 play

The original December 1, 2026 two-console race is recorded in
`gt3-da09-live-race-evidence.zip/da09-trace-run4.jsonl`.
Its source-only baseline is `research/gt3/da09_race_baseline.json`:

- Original retail Compete/Compete commands arrived at t=293.464 from
  both consoles (PFIM control payload `1001000000000000`).
- Corresponding `3100000000000000` control requests followed at
  t=294.463 (A) and t=294.465 (B). This is *observed ordering*,
  not a requirement that the PINE implementation reproduce wall times.
- First nonzero PFIS requests on **both** consoles at t=373.602.
- 1,796 time-series samples through t=899.664, at which point the host
  reported 6,902 / 6,901 original PFIS requests and 7,222 / 5,338
  PFIM requests. Both HostFS connections remained active; recorded native
  PFIS failures and PFWE FIFO overflows were zero.
- Neither game's original finishing/results lifecycle was demonstrated.
- A SHA-256 is kept for the original trace. The trace archive, proprietary
  GT3 data, and compiled experimental IRX are *not* added to this branch.

Re-check an optional local copy with:

    python -m research.gt3.da09_race_reference /path/to/da09-trace-run4.jsonl

`research/gt3/da09_reference.py` separately records the exact original
PFIM (8/0), PFIS (124/992) and PFWE (76/0/12) wire sizes taken from the
DA09 SIF-proxy/host codec. The source-only tests guard them.

## 2. PINE-side EE resident adapter work

The existing 32 KiB, native-owned EE resident adapter and 14 original
hooks remain intact. We extended the *host half* of its EE mailbox in
`research/gt3/mailbox_host.py`, without touching the game ISO or IOP:

- Verify original PFIM/PFIS request lengths before submitting to RpcBus;
  require exact STATUS, RESET, MESSAGE callback layouts before publication.
- Track one published callback per native EE event mailbox, and increment
  `callbacks_acknowledged` only after observing the native guest clear
  the event state. Publication alone never qualifies as consumption.
- While a callback is guest-owned, never publish another to that event
  slot; cap unsent host callback queues to 64 entries and fail closed on
  overflow (no silent loss or speculative retransmission).
- Refuse poisoned/unowned event-slot states, preserve original completion
  data-before-reply-ID ordering, and explicitly retire unsent host work
  after a partial transport fault. No retirement writes to guest memory.
- Preserve topology-generation reset handling: queued unpublished callbacks
  from old generations are discarded, but already published guest-owned
  callbacks are not reclaimed by the host.

This is an incremental hardening of the existing resident EE RPC path,
**not** proof of the high-rate race-frequency native execution path.

## 3. Next technical gates (not yet passed)

1. **Live-verified (December 1):** The PINE-installed EE worker services original game PFIM/PFIS traffic with native PFWE receipt acknowledgements.
2. Measure read/publish/ack latencies and 64-callback queue pressure under
   sustained PFIS load. Optimize PINE sampling only after proving process,
   generation and hook integrity remain guarded.
3. **Live-verified for startup-to-race (December 1):** Two unchanged original GT3 images on stock PCSX2 used only PINE-installed EE adapters; actual Compete, Waiting, track/car selection, race HUD and thousands of genuine PFIS requests were observed. The DA09 6.9k-per-peer duration and full race results remain separate gates.
4. Test VM shutdown, detach, reset and re-attach without unsafe re-use of
   native allocations. Do not automatically activate main until those pass.

## Focused tests

    python -m unittest -q \
      tests.test_gt3_mailbox_host \
      tests.test_gt3_session_key_announcements \
      tests.test_gt3_da09_pine_mailbox_contract \
      tests.test_gt3_da09_reference \
      tests.test_gt3_da09_race_reference

These tests use synthetic EE peers and the real reference trace's integrity
hash. They do not boot stock PCSX2 or modify the original game.


## 4. Follow-up EE reliability qualification (December 1, 2026)

PINE host-only regressions now exercise the equivalent of **6,902 original-size
PFIS exchanges per console**, with two independent synthetic EE mailboxes,
124-byte game-origin requests, full 992-byte replies and verification of
prior-frame delivery at each member offset. The test produced no failures,
future replies, or missing completions. It does not measure actual PINE
latency, PS2 EE instruction execution, game menu progression or race results.

A new native PFWE callback-ack timer defaults to **20 seconds**, validated
at construction (0 < timeout <= 60). If the guest never clears a published
event, the host fails closed, without clearing guest memory or retrying
callback publication. A late STATUS callback should therefore not leave
the host indefinitely reporting a healthy but non-progressing race.
The clock comes from the session's existing RpcBus monotonic clock.

The topology reset regression requires an old-generation callback to stay
guest-owned while the new RESET/STATUS callbacks remain queued in FIFO
order. An initial overly strict reset abort was rejected because it broke
existing reset semantics; the corrected implementation passes both the
pre-existing reset test and the new generation-order test.

`MailboxHost.traffic_snapshot()` now includes per-console:
`callbacks_acknowledged`, `pfwe_pending`, `pfwe_inflight`,
`pfwe_inflight_generation` and `pfwe_ack_age_ms`.
These are host-observed diagnostics, not proof that the original game
successfully applied a callback.

**Local focused result:** 67 PINE EE/DA09 regression tests passed; the
existing 32 KiB cooperative EE adapter independently cross-compiled to
1,296 bytes of MIPS-III code. This is a synthetic/offline validation only.
A live original PINE-only multiplayer race-entry/traffic trial is now documented in `reports/gt3-pine-only-live-original-race-2026-12-01.md`. Race finish, production lifecycle and exact-branch main-based qualification remain required before normal auto-admission.
