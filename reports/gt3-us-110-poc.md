# GT3 US 1.10 — native EE RPC relay proof of concept

Checkpoint 2026-11-27. **Successful experimental PoC**, not a release-ready protocol.

## Evidence

Original PBPX-95503 bootstrap, CRC 8AA991B0, revision 1.10. Original CORE.GT3 was decoded and signature-checked; 22 static anchors and 14 live EE anchors per instance passed. The modified core is a private, disposable copy with 17 checked original word replacements, a reserved EE arena, original-code adapter and dedicated cooperative callback worker. Stock PCSX2 2.9.129 Linux, independent profiles and Unix PINE sockets. No proprietary game image, BIOS or extracted executable is distributed here.

The adapter intercepts eleven game-specific SIF call/check sites rather than changing the global SIF request pool. PFIM/PFIS replies use separate mailbox request and completion IDs; PFWE callbacks are executed by a separate EE thread calling the original callback handler. Heap starts at 0x004E0000, adapter text at 0x004C0000, mailbox at 0x004D0000. See the patch plan and guest assembly. Native physical callbacks are ignored by the experimental core. No memory hooks are installed into an unmodified live game.

## Recovered contract

PFIM classes 0 = eight-byte control, 1 = reset, 2 = no-op, 3 = transaction membership (node index bits 27–29). PFIS class 2 selector: mode bits 27–29, sequence low 27 bits. Mode 0 initializes/submits, mode 1 collects previous sequence then submits current; EE mode 2 maps to mode 1 with asynchronous RPC. Mode 3 adjusts the minimum sequence and submits. Other class selectors update the floor. Three-entry per-node FIFO, 128-byte native record (selector + 124-byte frame), 992-byte aggregate. Older records are consumed; future records reinserted with 0xAC1DCAFE; failed retrieval produces 0xDEADBEAF. Error/future replies skip submission of the current frame. PFWE -1 topology (76 bytes), -2 reset event, -3 exception, -4 source-local node index plus eight-byte control message. Guest already inserts its own local control message. Host timeout/reset policy remains an approximation.

GUIDs are mapped self-first per console and the original game sorts GUIDs descending, then places competing drivers before live/broadcast slots. Original game announces role and waits for every connected node; native game performs configuration synchronization and frame handover.

## Live observations

| Configuration | Requests / completed | Published callbacks | Max sequence in retained final observation | Outcome |
|---|---:|---:|---:|---|
| 2 racers | 6050 / 6049 | 1878 | 2086 | Driving, remote car visibility and position changes |
| 2 racers + 1 Broadcast | 3438 / 3436 | 4771 | 349 | Race entered; external spectator camera displayed |
| 3 racers | 8069 / 8069 | 10317 | 969 | Three distinct cars drove at 48, 55 and 50 mph; positions 1–3 |
| 3 racers + 1 Broadcast, initial | 6970 / 6970 | 20914 | 0 | Connection accepted; one console returned to Arcade |
| 3 racers + 1 Broadcast, retry | 5090 / 5090 | 11160 | 0 | Role negotiation, course/class selection, vehicle selection; two OOM kills |

Counts are host observations, not proof of every guest consuming every callback. Some requests were still in flight at cutoff. The two-player collision attempt showed proximity and position exchange, not confirmed physical contact. No race finished. Synthetic 100-exchange streams passed at 3, 4, 5, 6, 8 nodes (2600 completions total); every node's previous-sequence payload and slot mapping checked. Original 23 relay/mailbox regression tests reran successfully before repository packaging.

The four-node retry used experimental coalescing of exact pending duplicate key announcements, reducing the pending callback queues to zero. The initial failure may have involved callback backlog, but causality is not proved. The retry was halted by the environment's 4 GiB cgroup RAM cap (oom_kill increased by 2). This does not qualify four-console racing. The option is off by default in the packaged host.

## Limits and roadmap

The official GT3 product page advertises six racing players. The US manual specifies a six-port hub and Compete/Broadcast per console. Six total consoles is the conservative engineering target; mixed roles beyond the live observations above and 7–8 total nodes are unqualified, despite eight internal slots and the native menu's six-driver check. Spectators participate in synchronization; they are not passive network clients. No hot joining or independent reconnect is demonstrated.

- Preserve experimental source and research-only profile; do not auto-register GT3 or silently patch live games.
- Qualify packaged launcher/build workflow, callback queue fairness, reset/disconnect behavior, normal guest error paths and timing.
- Complete races, collision synchronization, pause/restart and multi-node role mixes on adequately provisioned hosts; test six consoles and Windows separately.
- Integrate with PiNE.SOL/supervisor only after the safe installation and lifecycle strategy are resolved.

References: [official product page](https://www.gran-turismo.com/gb/products/gt3/), [US manual](https://manualmachine.com/gamesps2/granturismo3/1116585-user-manual/), [static report and source references](gt3-us-110-static.md).
