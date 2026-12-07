# Cobra original IOP network-device contract

Research checkpoint: 2026-12-07. Read-only/offline evidence, not a new runtime or gameplay qualification. The existing relay and experimental EE RPC replacement are unchanged.

## Objective

Preserve the original EE RPC completion path, IOP LIBNET service and INET networking stack. Investigate a guest-side network-device adapter as an alternative to replacing the synchronous EE RPC routine. Keep compatibility with the stock emulator and normal PiNE.LINK workflow as a requirement, not an established result.

## Observed initialization boundary

Three independent previously captured stock PCSX2x6 v0.2.22 Cobra EX cold-boot IOP snapshots showed the original AN986 driver registered with USBD, with its probe/attach/detach callbacks relocated correctly. Port 1 had no attached device; the gun on port 2 was initialized. INET's device registry head, tail and count were zero in all three captures. The AN986 allocation/instance counter was zero. These non-atomic observations do not establish that the registry was empty at every instant.

The original AN986 and INET modules were byte-identical between the locally recovered EX and JP dongles. Original module SHA-256:

- AN986: fe53518b32b6a74a9fb306f55688a17a66782e7f185b539f05390e2a2f32465d
- INET: f985aed5348485c981517bc39942c5c9dbab3b5c6736f60ef361b8281aba34c3

## Contract inventory

The names below are descriptive labels inferred from the original instruction flow, not recovered SDK symbol names.

| netdev ordinal | Responsibility | Direct AN986 call sites |
| --- | --- | ---: |
| 4 | Device registration | 1 |
| 5 | Device deregistration | 1 |
| 6 | General driver allocation | 1 |
| 7 | General driver release | 2 |
| 8 | Append packet to receive queue | 1 |
| 9 | Remove packet from transmit queue | 1 |
| 12 | Packet-buffer allocation | 1 |
| 13 | Packet-buffer release | 4 |

All 12 direct call instructions and their linked import destinations were verified against the same pinned original modules in each of the three snapshots (36/36 checks). The inventory covers the observed direct calls in the original AN986 module, not every possible INET export or indirect invocation.

Registration checks the supplied descriptor and the availability of required callbacks, allocates internal state, assigns a device identity, links the device into INET's registry and creates an event flag and worker thread. Deregistration terminates the worker and drains owned packet queues. The driver supplies callbacks whose inferred roles are start, stop, transmit and device control.

INET allocates and frees its own packet buffers. The receive-queue append operation does not itself establish delivery to the upper stack; native notification and worker-thread processing remain distinct responsibilities. The original receive worker removes queued packets, processes them through the stack and releases the resulting buffer. The original transmit callback removes a queued buffer, submits a USB transfer, and releases that buffer on completion or an error path. The separate start/stop and error paths are reasons to avoid directly setting interface-ready flags.

## Evidence and validation method

Use only original modules from the user's own local media and full 2 MiB IOP snapshots. The existing tools/cobra_iop_rpc_probe.py read_iop_snapshot helper was used in the earlier capture sessions. The offline check in this session matched unique resident module code against immutable, non-relocated instruction words, located the original netdev import/export tables, enumerated direct MIPS JAL instructions targeting the eight AN986 import stubs, and checked that each corresponding relocated call points to its original resident stub and that each stub jumps to the expected relocated INET export.

Snapshot SHA-256 and verified direct call count:

- 04789bf80d21a789e6dc12a4c0d3f0fa53f6a88b081ec6988079a46a20592672: 12
- 94ab7943d8a487ec121bbe1903bb112998b3dfd346202d9d33e78f42471b4e4b: 12
- 6b1088fa6cb30979593e05998325725af3f26ebc85f35ccf6d070eac22f2358f: 12

Negative checks rejected three malformed inputs: a truncated snapshot, an in-memory copy with one call instruction altered, and a zero-filled snapshot. No original game binaries or RAM dumps are included in this commit.

## Next gates

1. Identify and qualify the original notification and readiness lifecycle, including start, link change, receive notification, transmit completion and disconnect.
2. Determine a supported guest execution and memory-ownership strategy on stock PCSX2x6. Readable IOP RAM through PINE does not prove that PINE can safely create a guest worker, allocate guest-owned objects, or signal a native event.
3. Model buffer ownership and failure handling offline before attempting a device implementation. Include allocation failure, queue exhaustion, completion exactly once, and cleanup.
4. Demonstrate an actual registered device using the original INET lifecycle, then verify interface readiness and native RPC completion without the EE replacement.
5. Only after those gates, qualify bidirectional local traffic, cooperative selection, unskipped FMVs, combat, shutdown, and readers/printing on EX and JP. Compare against the existing relay and current experimental EE path. Windows performance and lifecycle remain separate acceptance gates.

## Limitations

This checkpoint reanalyzes previously captured EX snapshots; no new emulator run, device registration, network traffic, game-play test, or adapter installation was performed. The proposed boundary is supported by the observed original code and state, but stock-PINE-only feasibility remains unproven. Do not merge an unqualified adapter into main or describe these findings as a fix for the Windows regressions.
