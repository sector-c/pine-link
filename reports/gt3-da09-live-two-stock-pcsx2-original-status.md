# GT3 DA09: two actual stock-PCXS2 IOP peers and original EE topology

**2026-12-01, disposable research. Not a complete i.LINK session.**

Two actual stock PCSX2 2.9.129 Linux emulator processes, independently launched on isolated X displays and separate PINE ports 28111/28112, booted original unmodified GT3 USA v1.10 (CRC `8AA991B0`). The private game-specific data-only loader installed the independently built research DA09 `PDI1394.IRX` in both. Each kept its own private HostFS `PINEGT3.TX/RX` files and IOP generation, with a Python `HostFsRpcSession` connected to both. No replacement of the original game image or emulator binary, no borrowed unowned EE executable region.

**Live read-only original EE memory observations on both simultaneously running games:**

| Original EE address | Console A | Console B | Meaning |
|---|---|---|---|
| `0x004AB1F8` | `0x454E4950` | `0x454E4950` | Actual `PINE` GUID prefix |
| `0x004AB238` | `2` | `2` | Game's original Pdi1394Status nodeCount |
| `0x004AB23C` | `3` | `3` | Game's original nodeMask (both nodes) |
| `0x004AB1CC` | `0x000C4248` | `0x000C4248` | Non-null original EE PFIM server bind |
| `0x004AB1F4` | `0x000C42F4` | `0x000C42F4` | Non-null original EE PFIS server bind |

Both games simultaneously displayed the original **i.LINK Battle Settings** screen. This is a real two-node original-game STATUS callback and native SIF binding, substantially beyond the previous single-local-node DA07 milestone.

**Blocked at actual game connection barrier:** the Console ID slot remained blank, rather than displaying Compete/Broadcast. The independent IOP diagnostic spool recorded **PFIM callback count 0 and PFIS count 0 on both guests**, even though STATUS had been accepted and both EE SIF clients were non-null. HostFsRpcSession likewise recorded zero original G3RP PFIM/PFIS calls. We therefore do NOT claim that original `runConnectPage` key exchange, `runWaitOtherPage` barrier, racing or results worked.

**Follow-up hypotheses constrained by evidence:** original `pdi1394_send_msg` (which loops until `sceSifCheckStatRpc` is idle and `sceSifCallRpc` returns 0) may be blocked before the original IOP PFIM server is entered; alternatively, menu initialization may be blocked before `sendKey`. This is **not established**. Compare original EE client busy/queue state and first PFIM dispatch, using the game's known original call sites rather than inventing replies.

A controlled trial restored DA07's two native IOP SIF service queues, retaining DA09's single-flight relay and separate PFWE callback worker, and rebuilt a complete MIPS-I IRX (~21 KiB). The same two-node original EE STATUS and native binds appeared, but PFIM/PFIS remained zero. Thus merely merging or splitting SIF queues does **not** solve the barrier. A second trial placed dedicated original PFWE callbacks on a separate IOP worker to prevent potential host-file-pump deadlock; the same limitation remained. The worker and per-service diagnostic counters are preserved in the research IRX to make the next cause observable.

The bounded HostFS connection also needed an idle PING from the host independent of RPC DATA; idle liveness support and regression tests were added on this branch. Previous sessions without a sustained heartbeat timed out.

**Local verification:** 59 focused Python/C regressions passed after the native worker changes; the experimental full IRX compiled for MIPS-I. Neither the test count nor the two-node STATUS evidence implies passing the i.LINK connect barrier.

No proprietary ISO, BIOS, screenshots, emulator binary, or game media was committed.
