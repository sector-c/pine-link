# Unified engine capabilities for the PiNE.LINK GUI

**Status:** integrated PH-08 foundation. Not a finished GUI state stream, gameplay handshake monitor, production Cobra relay, or authorization for additional game writes.

## Trusted data-only capability model

The shared [`engines/contract.py`](../../engines/contract.py) catalogue exposes immutable `EngineCapabilities` and the `SessionDriver.poll()/close()` owner-thread protocol. The protocol registry derives capabilities from **trusted engine IDs and validated session capacity**, never from unauthenticated game-supplied declarations. Optional profile `capabilities` metadata must exactly match the trusted engine policy and cannot grant extra players, wider membership, automatic attachment or executable imports.

| Engine | Eligible active nodes | Attachment policy | Membership | Independent staging |
| --- | --- | --- | --- | --- |
| ee-ring-relay-v1 (TC2/TC3) | 2 | legacy-auto-pair | fixed | no |
| ee-ss2-ring-relay-v1 | 2 | legacy-auto-pair | fixed | no |
| gt3-managed-v1 (GT3 USA 1.10) | 2–8 transport slots | managed-only | pre-frame-confirmed | yes |
| system2x6-observe-v1 (Cobra EX/JP) | 2 | observation-only | fixed | no |

The capability catalogue is *descriptive metadata*. It does not make Cobra's opt-in original EX phase-89 research barrier a production transport, enable JP behavior, change Windows Cabinet Manager authorization, bypass ownership/generation/quarantine checks, or grant GT3 mid-race membership changes.

## GUI separation of concerns

A prospective GUI should distinguish these four separate observations rather than reducing them to a single green connected light:

1. **Connectivity and ownership**: `HubManager.snapshot()` reports endpoint, virtual slot, discovered identity, VM status, process-ownership confidence, generation and quarantine. Only process-owned, explicitly authorized endpoints may receive managed commands.
2. **Session lifecycle**: `HubManager.drain_events()` reports hub/session changes. `SessionDriver.poll()` and `close()` are owner-thread bounded operations; a cleanup failure or uncertain ownership is a fault and must not be displayed as a clean disconnect.
3. **Game-specific handshakes**: GT3 pre-frame membership and Cobra original phase-89 are distinct from transport health and must be derived from their validated, *read-only*, game-specific diagnostics. They are not currently present in the shared capability model or a live unified GUI event stream.
4. **Health and cancellation**: game packet receipts and link mode, process exit, relay closure/timeout, and user cancellation are separately recorded. Cobra long-session graceful relay shutdown remains an open [issue #25](https://github.com/sector-c/pine-link/issues/25).

The eventual GUI state adapter should consume immutable read-only snapshots and event records, not poll emulator guest RAM from a UI thread or infer authorization from a user switch. Avoid showing the experimental Cobra barrier as a default production toggle.

## Integration limits and validation

This consolidation cherry-picks PH-08's trusted capability catalogue, optional declaration validation, and small policy checks into current main, **without** replacing modern Windows process-ownership or Cobra relay code with an older branch version. Existing data-only protocol schemas remain accepted. The four PH-08 `test_engine_contract` tests cover recognized profiles, capacity limits, observation-only Cobra, escalation rejection, and driver shape.

Local snapshot validation on Python 3.13.5: **809 tests discovered, 795 passed, 14 platform skips, 0 failed**. These are offline unit tests, not a new live emulator qualification or native Windows runtime acceptance. The remaining PH-08 research branch contains GT3 lifecycle, host transport and fault-recovery changes that must be reviewed and integrated separately. The Cobra CBRLOAD-free hotfix and GT3 qualification branches remain independent draft research until their release gates pass.
