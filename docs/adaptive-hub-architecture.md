# Adaptive eight-port hub — architecture decision

Status: accepted design direction for PH-08 onward. This describes the persistent hub target, not a claim that all engines are already integrated or live-qualified.

## Product identity

PiNE.LINK is one protocol-driven virtual i.LINK hub for independent stock emulator instances. Its eight logical local discovery slots are infrastructure, not eight guaranteed game participants. It adapts to a recognized game's validated protocol and trusted engine capabilities rather than requiring the operator to select a cable or hub mode. It relays game-layer communication, not a general IEEE 1394 hardware bus.

## Separate capacity and identity domains

- Hub capacity: up to eight configured logical discovery endpoints, independent of selected game. Disabled slots retain their logical positions; no need to renumber them when the operating protocol changes.
- Protocol capacity: the minimum and maximum active multiplayer participants permitted by the trusted engine and the validated profile. Profile `nodes` represents an upper bound (equal to the required count for fixed-pair engines); it cannot increase the engine limit.
- Session capacity: the number of actual leased participants, within that protocol's permitted range. Temporary single-node managed staging leases are not multiplayer sessions and count toward the current selected-protocol allocation budget.
- Session-local node identities and routes are separate from physical endpoint slot numbers. Any eligible configured slot may participate; a two-node protocol does not reserve only slots 1 and 2.

| Recognized game | Shared discovery slots | Active multiplayer nodes |
| --- | --- | --- |
| Gran Turismo 3 | Up to 8 | 2–8 transport nodes, profile may narrow maximum |
| Time Crisis 3 | Up to 8 | Exactly 2 |
| Time Crisis 2 | Up to 8 | Exactly 2 |
| Silent Scope 2 | Up to 8 | Exactly 2 |
| Cobra: The Arcade | Up to 8 | Exactly 2 for experimental managed pair observation; no qualified hub relay |

The discovery column is a shared hub-wide pool, not eight slots per game. GT3's transport limit is not an eight-driver qualification claim.

## Selection and allocation

Discover configured local endpoints continuously when unleased, even when another game is selected or its allocation is full. Exact supported revision or verified arcade fingerprint, profile validation and arbitration establish eligibility; they do not authorize writes.

For the current development scope, one selected protocol and one active multiplayer cohort are sufficient. Keep existing single-game arbitration and the aggregate selected-protocol lease limit, including staging. Surplus compatible endpoints remain detected and waiting; incompatible endpoints remain detected but ineligible under the selected protocol. Do not send either group session traffic or modify them merely because the hub sees them. A third TC3 console must not disrupt the active pair. Select another protocol only through the existing cleanup-gated selection/reset policy.

Actual admission must additionally satisfy each engine's attachment, lifecycle, ownership and safety requirements. No automatic write path is implied by detection; no unverified dynamic membership is implied by capacity. GT3 retains the qualified pre-frame membership boundary and the post-PFIS lock. Cobra observation remains separate from future writable relay qualification. Faulted sessions must release only confirmed-clean leases; uncertain cleanup remains quarantined.

## Implementation scope and future extensibility

PH-08 migrates the existing engines behind the common persistent-hub contract. PH-09 exposes discovery, protocol capacity, eligibility, allocated membership and status separately in configuration/UI. PH-10 qualifies surplus endpoints, incompatible revisions, transitions and recovery, without treating unqualified gameplay as supported.

Multiple independent pairs of the same game (e.g. four TC3 consoles as two isolated two-node sessions) and simultaneous sessions of different games are optional future enhancements, not PH-08 requirements or current features. Future support would require session-scoped protocol selection, per-session capacity rather than the current aggregate selected-protocol limit, exclusive endpoint allocation, independent fault and cleanup policy, and separate qualification. Preserve the session/driver abstraction so this can be added without changing game engines merely to multiplex sessions. Do not remove current arbitration or raise any active-node limit to enable it prematurely.

## Acceptance examples for subsequent implementation and tests

- TC3 detected on slots 3 and 7: those slots may form a two-node cohort when the engine's admission gates pass.
- Four compatible TC3 endpoints: one pair active, remaining two detected without session writes or routing; no second pair in the current scope.
- Mixed TC3 and GT3: all configured eligible-for-discovery endpoints remain visible; never combine incompatible profiles in a multiplayer session.
- GT3: allow only the configured capacity and verified membership transitions, independent of the eight-slot discovery pool.
- Ending a session after confirmed cleanup makes its endpoints available for rediscovery without shrinking the hub or restarting PiNE.LINK.

## Current implementation boundary

HubManager already separates its eight-slot discovery directory from the selected protocol's aggregate lease budget. EngineCapabilities already defines supported active sizes and trusted attachment/membership policy. Legacy pair engine migration to persistent operation remains PH-08.07–09 work; this decision does not implement it. The documentation update does not change runtime behavior or qualify future features.
