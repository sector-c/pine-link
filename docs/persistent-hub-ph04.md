# PH-04 — Generation-aware virtual i.LINK topology

This is an offline host-model foundation, not native GT3 hot-plug. No guest writes, native installation, public CLI admission or live launcher changes are introduced. The existing fixed `engines.ee_rpc_relay.RpcBus` is unchanged.

## Contract

- `hub.topology.DynamicRpcBus` accepts explicit PH-03 NodeToken snapshots for zero to eight distinct logical slots. Zero and one member are idle; PFIM/PFIS operations require at least two members.
- `register`, `remove` and `reconfigure` change membership at a caller-selected model boundary. Validation occurs before replacing the existing bus. Slot ordering is deterministic, unchanged membership is a no-op, duplicate slots or observed process identities are rejected, and older or conflicting per-slot observations are rejected even after removal.
- Every changed membership creates a new topology generation and a fresh underlying RpcBus. Surviving exact tokens retain their eight-byte model GUIDs. Newly admitted or replaced tokens get distinct, never reused model GUIDs within this topology lifetime. These are synthetic identifiers, not hardware-assigned GUIDs.
- `logical_mask` represents the actual configured hub slot bits. The existing GT3 STATUS payload retains compact peer-relative indices with self first. These masks must not be confused.
- Routed submits and drains require current generation-scoped routes. Completion and callback deliveries carry their route; consumers must check `is_current(delivery.route)` immediately before publication. This guards changes in membership, not every same-membership native reset. The existing RpcBus native PFIM reset behavior is unchanged.
- All undrained requests (pending and completed) from the old generation are reported as host-level cancellation records; old queues, completions and callbacks are retired with that bus. A newly configured bus emits fresh STATUS callbacks. Surviving members are listed in `Transition.reset_required`. These notices do not constitute native RESET delivery, safe cancellation of a guest mailbox request, or authorization to publish callbacks into an existing VM.
- `lock_race` refuses membership changes. `open_lobby` is an explicit model unlock, not proof of a native lobby. If a member departs during a locked model race, the caller can `abort` the whole generation and subsequently configure a fresh group. No seamless mid-race joining claim.
- One owner thread. The caller must supply current hub observations and enforce a native-safe boundary. The model does not yet consume HubManager discovery events or replace FullResidentHost/MailboxHost. PH-05/06 must integrate adapter lifecycle, native state detection, mailbox draining/cancellation and reset acknowledgement before enabling writable dynamic membership.

## Verification (2026-11-28)

Seven new tests pass on Python 3.13.5. They cover expansion from zero through eight and contraction to zero; sparse slot masks, stable survivor GUIDs and replacement; atomic rejection of invalid membership; retired observation rejection; pending and undrained completion invalidation with request-ID reuse; race locking/abort and foreign bus scope; and 100 synthetic PFIS rounds after each of ten successive configurations (2,3,4,5,6,7,8,6,3,2). Each exchange verifies peer-relative frame content and unused-slot padding. 1,000 rounds, 4,600 per-peer frame completions. New STATUS callback content is checked for each topology.

The focused suite (new topology, prior hub tests, fixed GT3 multinode, relay fault and mailbox tests) passed 46/46. The reconstructed research checkout with PH-03 files and these additions passed 352/352 tests. This is not the complete current-main checkout: it omits later main-only SS2/Cobra integration tests and contains the research branch versions of unrelated components. The exercised RpcBus, multinode test and PH-03 node/manager sources match their main blob hashes. No real emulator test was performed for this phase.

## Remaining PH-04 native gates

Determine how real native GT3 handles peer arrival/departure and bus reset, establish an observable quiescent lobby boundary, map cancellation records to a safe guest handshake, qualify native callback delivery, and test surviving emulators across membership changes. Until then, keep the existing live managed session fixed-membership. A pure model transition is not evidence of real hardware or PCSX2 hot-plug.

Next: PH-05 per-node managed installation lifecycle and a guarded adapter boundary; PH-06 native lobby/session qualification.
