# GT3 stock no-staging PFIM test: genuine sync and NOWAIT replies, unsafe responder stop

Date: 2026-11-28 UTC. Research branch `research/gt3-dynamic-install`. These are **disposable, original USA 1.10 GT3 / stock PCSX2 2.9.129 EE-recompiler** trials. Game ISO, emulator and private BIOS were unchanged; no proprietary data was committed.

## Purpose and setup

Combine the paused **host-managed native heap metadata reservation** (previously tested for original-SIF pass-through) with the narrowly audited, real-game two-site PFIM bridge. The allocation is inside GT3's normal heap, but is produced by a **paused host mutation of native allocator Rep links**, **not** by invoking GT3 `memalign`. There is **no borrowed/unowned 1 KiB executable bootstrap buffer**, and the original game `malloc` instruction is untouched.

The allocation at `0x004CED80` was 64-byte aligned and 32 KiB. The 1,600-byte combined adapter + eleven original-SIF pass-through landings was linked for that exact arena and its mailbox at +0x1000. Actual linked MIPS `rpc_call` prologue and completed NOWAIT PFIM-retirement words passed the new verifier. During paused original-game identity, native Rep/header, code and original-JAL checks, all eleven original i.LINK sites were installed: **two real PFIM `rpc_call` redirects** (`0x0026E8F0`, `0x0026EBF0`) and nine unchanged/original-SIF pass-through landings. The host then resumed PCSX2. No original game image or global SIF implementation was modified.

## Trial 28045: real PFIM control traffic reached the owned adapter

The game was navigated by normal controller input from its title menu through **Arcade Mode → I.LINK Battle**. A small PINE responder explicitly accepted only two verified shapes:

| Real guest request | Selector | Send size | Guest payload | Host result |
|---|---|---:|---|---|
| 1 | `0x00000000` | 8 | `0x00000240, 0x00000000` | Result 0 published, reply ID 1 |
| 2 | `0x40000000` | 0 | Empty | Result 0 published, reply ID 2 |

Both were observed from real original-game calls after the **no-staging** reservation. The host never wrote the guest-owned slot-state word. These results provide stronger combined evidence than the earlier seven-request test, which still depended on a temporary executable staging buffer.

**Important failed teardown:** The bounded responder quit at its deadline after those two replies. GT3 subsequently issued **request 3**, a synchronous selector-0, 8-byte control, **before any responder was available**. It timed out inside the guest adapter and set the PFIM mailbox state to **4 (poisoned)**. A replacement responder detected that state and explicitly refused to replay or clear it. Final sampled PFIM header: `[4, 3, 0, 8, 0, 0, 0, 0]`; PFIS and PFWE event states were both idle. The original temporary malloc instruction was still untouched.

Because the PFIM slot was poisoned and future game return-address quiescence was not provable, **the eleven JALs were not restored for continued gameplay and the arena was NOT freed**. The disposable PCSX2/Xvfb processes were terminated. This is **not** a clean uninstall or successful multiplayer session. It demonstrates a serious responder-lifetime dependency: leaving an installed bridge active while stopping its host is unsafe, even after earlier requests completed.

## Trial 28046: attempted immediate quiescent restoration did not reach i.LINK

The second disposable instance reproduced the same **0x004CED80 host-native heap reservation**, code loading, exact two real PFIM redirects and nine original-SIF landings with the temporary malloc instruction unchanged. A one-shot monitor was configured to acknowledge the first synchronous PFIM reply, wait for guest slot idle, pause, verify all eleven mixed hook words and native code, restore all eleven originals, and resume only if every check passed.

The controller/navigation sequence instead entered GT3's Options page, and **no qualifying original-game PFIM request arrived within the deadline**. The monitor terminated the disposable VM. No guest PFIM completion, instruction restoration during that run, or native free can be claimed.

## Engineering conclusions

- **New positive evidence:** real stock GT3 used two native-owned RPC entry points with no borrowed executable bootstrap. One actual synchronous and one actual NOWAIT PFIM call completed through a local host.
- **New negative evidence:** bounded responders are not safe to detach while the game can produce another PFIM request. Guest timeout poisons the mailbox; host must fail closed and discard the disposable VM, not clear state speculatively.
- **Still open:** a continuously attached host with a *game-proven quiescence* handshake, same-session restoration with PC/JIT safety and native free, exclusive native memory ownership beyond a paused Rep structural transaction, actual PFIS/PFWE game transport, and two simultaneous linked consoles.
- **Operational rule:** pause/restore/free must never be inferred from an arbitrary idle readback or from a successful prior message. The actual game producer must be stopped, all guest callbacks/RPCs drained, and no in-flight execution inside the adapter must remain.

The standard `research/gt3/paused_pfim_bridge.py` remains **fail-closed**, requiring the VM paused and all PFIM/PFIS/PFWE state words zero before instruction restoration. It correctly would refuse restoration from the poisoned 28045 state. The experiment used a private disposable installation/responder script, not a production installer. No BIOS, ISO, private guest dumps or emulator binary were committed.
