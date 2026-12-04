# GT3 DA08: original IOP SIF transaction core

**State: MIPS-I compiled transaction state machine; no loadable replacement PDI1394.IRX and no live GT3 gameplay using this path yet.**

This change adds `research/gt3/iop_gt3_sif_proxy.c`. It is the layer between the already-working C HostFS peer (`iop_hostfs_peer.c` and `iop_hostfs_ioman.c`), the compiled GT3 PFIM/PFIS/PFWE packet codec, and the future real IRX's original SIF RPC handlers.

The pure C core validates original PFIM commands (8 bytes for message, otherwise zero) and original PFIS frame requests (124 bytes), serializes exactly one outstanding original RPC for the guest, and produces a completion only after it receives an exact matching host response (PFIM empty or PFIS 992 bytes). On peer disconnect, malformed response, CRC/transport failure, unexpected service/request ID, or bounded poll expiration, the transaction is marked failed and **never silently reported as delivered to the game**.

It also handles host-origin PFWE STATUS (76 bytes), MESSAGE (12 bytes), RESET (zero bytes) through an injectable event function. That event function is **NOT** the actual IOP-to-EE sceSifCallRpc: the future IRX must implement it using a properly bound EE PFWE SIF client and preserve callback ordering. Polling is explicitly done before testing connection presence so a guest that boots first can accept a later HostFS HELLO.

## Evidence

Local equivalent source `research/gt3/iop_gt3_sif_proxy.c` compiled for PS2 IOP MIPS-I using freestanding Clang, and its native C build passed 8 independent SIF transaction tests against the actual compiled C IOP HostFS peer and the real Python `HostFsRpcSession` with `RpcBus`. They exercised host-first/guest-first, host restart, PFWE status, PFIM with peer MESSAGE, mode-0-then-mode-1 PFIS 992-byte replies, single-flight backpressure, and bounded original-SIF failure.

Local complete research tree: **1,224 tests, 17 skipped, zero failures**. A focused subset (63 tests) passed. This does not prove the GitHub CI of the final merged commit or run SIF in stock PCSX2.

## Still missing for actual GT3 multiplayer

1. A **relocatable PS2 IOP IRX** with correct IOP module metadata, import/export tables and SIF library imports, compiled and fixed up with PS2SDK `srxfixup`. LLVM relocatable `.o` is not a loadable `.IRX`.
2. Native `_start` and worker scheduling; actual PFIM and PFIS SIF server registration and synchronous EE-compatible reply lifecycle; actual PFWE callbacks using `sceSifBindRpc` and `sceSifCallRpc`. The IRX must use IOP semaphores correctly, protect concurrent SIF/host worker access, supply a fresh IOP generation nonce and enforce an emulator-aware reset/replay policy.
3. **Live** first boot/late host attachment on independent stock PCSX2, then a successfully played two-console GT3 race and disruption tests. The data-only module loader and separate private per-game staging already exist, but production activation remains disabled until this qualification.

No user ISO modifications, process termination, native EE code hooks or default protocol changes are made by this commit. The package must remain research-only until full end-to-end proof.
