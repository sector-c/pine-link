# GT3 DA02: non-owning resident observation and IPC reconnection

**Date:** 2026-11-30. **Scope:** controlled research, not writable
reattachment, independent adapter installation, or reset qualification.

## Implementation

Commit \`30deaf7024101d974cd19ff106990ce3ab072641\` adds
\`research/gt3/direct_resident_lease.py\` and 14 synthetic regression tests.
The read-only \`DirectResidentLease\` checks an already-pinned local PINE
connection, exact GT3 revision/running state, the original SIF context's
magic words, the expected registered adapter handler, worker proof magic,
ready/handoff, worker thread, fresh adapter build-generation marker,
fault/status and monotonic heartbeat/ACK observations. It samples twice
and rejects changes to the handler, thread, generation or ownership fields
within one observation. Transient heartbeat stalling never remains "active"
merely because an earlier heartbeat advanced.

Any observed inconsistency, process/transport pin loss, or observable
reset/fault permanently invalidates this *monitor instance*. Neither
"observed-active" nor its CLI returns installation, gameplay, callback
publication or memory-write authority. The expected handler and generation
are explicitly supplied inputs, not cryptographically authenticated facts.
A VM reset/save-state rewind that occurs completely between samples
remains undetectable with stock PINE if its observed data returns to the
same values.

The bounded, opt-in Linux diagnostic is:

    python -m research.gt3.direct_resident_lease /absolute/pcsx2.sock \
      --generation 0x01234567 --handler 0x01800100 \
      --mailbox 0x01802000 --seconds 10

The example values are *placeholders*, not an installation recipe. Supply
the actual generation, handler, mailbox and existing prepared adapter
location from a controlled experiment. A diagnostic success never authorizes
replay, restoration, new writes, or running against a normal unmodified GT3.

## Regression

Exact locally tested Git blob IDs matched the commit:

- \`research/gt3/direct_resident_lease.py\`:
  \`531b5c7cd462a66b972795cbb7433e3b0d6a688e\`
- \`tests/test_gt3_direct_resident_lease.py\`:
  \`e433fecc3eb88ade950e87b7cebe273088527cea\`

14 new focused tests passed. Full retained checkout:
**1,049 discovered, 1,032 passed, 17 skipped, zero failures/errors**.
Full suite log SHA-256:
\`f2f6b501e30de3efe47694d324455a1d184eb39d93b6622de19d1da818ab6e88\`.

## Live stock PCSX2 experiment

Stock Linux PCSX2 2.9.129, original USA 1.10 ISO (SHA-256
\`0946bb943a766d0afe057fbff5aa96132b16a797f3e3edc985a3b6d2f3afee0e\`),
isolated scratch profile, null memory-card slots, independent launch
outside Cabinet Manager, software renderer and Xvfb. A disposable test
harness used **the prior opt-in experimental handoff and STATUS-ACK adapter**
with its existing managed staging safeguards. No new unowned guest writes
were made by the monitor.

The first run reached the game's pre-link state but its external X11
client lacked the correct authority file before UI pause; the test was
cleaned up. Retried with the corrected Xauthority environment, staged a
2,736-byte experimental adapter while paused, then resumed and entered
GT3's own Arcade > i.LINK Battle using normal menu input. Native PFWE
handoff completed with registered handler \`0x00AFC790\`, thread ID 21,
readiness/handoff both 1 and generation label \`4091733173\`.

- On the original pinned IPC connection the read-only monitor observed
  worker heartbeat **10**, then **303**, and reported \`observed-active\`.
- The harness closed that *PINE connection only*. The PCSX2 process
  remained running.
- A fresh independently opened pinned PINE connection observed the
  **same** handler, generation and worker thread, with heartbeat **303**
  then **596**, again \`observed-active\`; writing was not authorized.
- Deliberately closing the new IPC connection made its existing monitor
  permanently reject further observations with "pinned endpoint generation
  changed". A third fresh IPC client was still able to read original GT3
  metadata, and the emulator was still alive.
- The existing *owned disposable test harness* then used its previously
  established process cleanup fallback (emulator exit -9; hub and Xvfb
  exit 0). This was **not** non-owning cleanup of a production emulator.
  Cgroup OOM and OOM-kill counters remained zero.

Live test harness SHA-256:
\`d1db5564b7ce6dc470fbcca5e5fd9761899c6d3d6bb9699ffd7df748639b7a2f\`.
Live log SHA-256:
\`641b3b3a261fec5738da4d34e4db4c283c52fdf30c3373a6d0d78a9d9d70a1f5\`.

## Decision and remaining gates

**Read-only observation through an IPC disconnect/reconnect is verified.**
The research guest can remain active across an observer disconnect, and
the old monitor fails closed. The live test did not attempt to restore
the pending PFIM/PFIS queues, resume callback publication, test multiplayer,
perform guest reset/load-state, or qualify independent installation.
An observed steady worker is not proof of safe callback handoff, exhaustive
exactly-once delivery or trusted reset generation.

Before automatic writable direct attachment: establish a supported
execution/cache-coherence boundary, guest allocation and authenticated
reset-session identity, non-owning failure policy, authoritative outstanding
request/callback reconciliation and rejoin qualification. Retain PR #38
as a draft and keep the default managed path unchanged.
