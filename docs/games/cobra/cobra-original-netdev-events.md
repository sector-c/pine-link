# Cobra original INET event notifications

2026-12-07. Follow-up to cobra-original-netdev-contract.md. Offline observation only; no new guest or host runtime changes.

## Evidence

The exact original AN986 and INET module hashes and the three EX IOP snapshot hashes are those pinned in the preceding contract report. The original event import tables were decoded and all direct calls to those imports in the original executable ranges checked against the relocated resident instructions. The four common imported functions in each capture point to the same destinations in both modules; this is not independent fingerprinting of the kernel implementations.

PS2SDK public event API reference: https://ps2dev.github.io/ps2sdk/thevent_8h.html

| Kernel event API | AN986 direct calls | INET direct calls |
| --- | ---: | ---: |
| CreateEventFlag | 1 | 1 |
| DeleteEventFlag | 2 | 5 |
| SetEventFlag | 5 | 8 |
| iSetEventFlag | 0 | 1 |
| WaitEventFlag | 1 | 2 |

All 26 direct call sites matched in each of three captures (78/78). The offline check rejected truncated and zero-filled dumps, a changed call instruction, an unlinked import and an inconsistent shared import destination. Original EX and JP AN986/INET modules were previously verified byte-identical. No JP dynamic event behavior is established.

## Interpretation

The original receive completion path appends an INET-owned packet to the receive queue before notifying the INET worker through its native event object. The worker uses an OR/clear event wait, handles the receive notification and drains the queue under native synchronization before waiting again. Queue insertion alone is not a delivery or wake-up mechanism. Multiple arrivals can be handled in one wake-up; the event object is not a per-packet counter.

Driver-private hardware completion waits are distinct from the INET worker event. The original transmit completion path releases its packet on completion or the terminal submission error path. Driver disconnect notifies the original worker; worker stop and cleanup involve native callbacks and cancellation of outstanding work. These are static control-flow observations, not a trace of an attached Ethernet device.

The original AN986 device was not attached in these three snapshots. Successful device registration, interface readiness, link-change notifications and packet delivery have therefore not been observed in this experiment. The exact hardware-to-interface readiness sequence still needs qualification. Do not equate identifying event imports with proving a viable adapter.

## Next feasibility gate

The stock PiNE.SOL client exposes memory access, metadata and status, not a general IOP scheduler or driver lifecycle API. The pre-existing offline IOP bridge build also explicitly identifies guest allocation, relocation and callbacks as unqualified. A safe device implementation needs a supported execution and ownership strategy, native registration and notification, bounded queues, and retirement without stale callbacks. Do not treat an arbitrary memory write or forced interface-ready flag as native initialization.

First qualify those prerequisites in a controlled environment without altering the original EE RPC semantics; compare against the existing relay. If the stock emulator cannot support this contract reliably, evaluate upstream AN986 emulation separately rather than requiring a custom build silently. This report adds no executable runtime and authorizes no guest modifications. No new emulator session or gameplay qualification was performed.
