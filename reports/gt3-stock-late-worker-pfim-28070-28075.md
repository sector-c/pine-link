# GT3 USA v1.10: original PFIM-driven callback worker entry succeeds in two live stock emulators

2026-11-28 UTC. Disposable original GT3 and stock PCSX2 2.9.129 EE-recompiler research. **NOT linked multiplayer, PFWE event proof or production use.**

## The missed startup hook

The earlier experimental worker binding intercepted one original driver-init JAL at `0x00102AC8`, redirecting to `native_bind` after GT3 native-heap initialization. A fresh pair (PINE 28070/28071) verified the 3 extra PFWE/binding code sites had been modified, entered original **Arcade Mode → I.LINK Battle**, and acknowledged **two genuine PFIM control requests per VM**. Nevertheless, original-game worker magic, ready state, heartbeat and thread ID all remained **zero** in both VMs through the bounded 350-second session. They were disposed. The original binding JAL is thus **not a qualified startup trigger** for the observed menu path.

## Alternate late-start entry

A new opt-in guest file `research/gt3/guest/late_worker_pfim.inc.S` is appended to the cooperative `native_adapter.S` plus original-SIF pass-through landings. Its `native_pfim_late_entry` is called directly by the two game-proven PFIM CallRpc sites (`0x0026E8F0`, `0x0026EBF0`). The wrapper saves **all eight 64-bit RPC register arguments**, the original return address and the original guest stack context; it claims `worker_starting=2` before calling the native GT3 thread-helper `0x00269C30` for the existing `native_worker` and allocated 16 KiB stack. The helper's thread ID is recorded at mailbox+0xB14; an invalid ID poisons readiness. The wrapper restores the original arguments/return address and **tail-jumps** to `rpc_call`, so it reads the original stack argument at `0($sp)` rather than the wrapper's frame. Repeated calls see readiness nonzero and do not create another worker.

`late_worker_plan.py` verifies the **linked MIPS machine words** of the prologue, saved registers, mailbox gate, CreateThread helper call, return-state handling and final restored tail jump. It refuses arbitrary ELF symbols or invalid mailbox addresses. It updates only those **two proven PFIM sites** in the 11-site scoped bridge, preserving nine original-SIF pass-throughs. A separate opt-in `worker_entry='late-pfim'` is available for the **offline** 14-site full-driver plan; it does not authorize a full live install.

A first preflight attempt (28072/28073) correctly rejected a stale *local research source* lacking the completed-PFIM NOWAIT-retirement instructions **before installing game RPC hooks**; the disposable VMs were terminated. After rebuilding from the corrected tested cooperative adapter, the linked 1,792-byte code passed the 11-site original-SIF audit, the completed-PFIM machine check and the new late-entry machine check.

## Successful two-console live trial 28074/28075

Two additional independent stock recompiler VMs, each with a strictly checked original GT3 32 KiB native-heap metadata reservation at `0x004B2C80`, were equipped under pause with the corrected late-start PFIM adapter. Both had local PINE sockets, separate private profiles, an attached continuously polling PFIM host, and original ISO/BIOS unchanged. **No original driver-init/PFWE-address code sites were modified in this test**; the only real network call diversions were the two PFIM late starts, alongside nine original-SIF preserving pass-throughs.

Both original GT3 games navigated to Arcade Mode → I.LINK Battle. The resident host published **two real PFIM completions on each console**. Independently, the guest EE worker fields changed to:

| Observation | PINE 28074 | PINE 28075 |
|---|---|---|
| Worker magic | `0x504C4E4B` | `0x504C4E4B` |
| Ready | 1 | 1 |
| Guest worker thread ID | 21 | 21 |
| Initial observed heartbeat | 684 | 669 |
| Final observed heartbeat | `0x4330` | `0x42E2` |
| Original game running / host fault | Running / none | Running / none |

The matching thread ID values are per-process. Continued heartbeat growth through the bounded 220-second session demonstrates the cooperative callback thread **actually started and kept running** in both independent EE guests. Both game processes and X displays were terminated afterward. Their host-reserved arenas were **not native-freed in-session**; releasing a possibly referenced worker stack would be unsafe.

**Not demonstrated here:** PFWE event callback delivery into the original game, original-game PFIS 124-byte/992-byte frame synchronization, completed i.LINK pairing, worker reaping and native release during the same game process, EE JIT invalidation for arbitrary already-compiled code or linked racing. The new entry removes a concrete worker-startup failure without satisfying those later gates.
