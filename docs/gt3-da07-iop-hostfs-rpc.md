# GT3 DA07: IOP HostFS RPC transport and original-service routing

**Status: compiled IOP-targeted transport and original-service RPC reference implementation. NOT a loadable PDI1394.IRX; NOT a live multiplayer implementation. No automatic game activation.**

## Implemented

- `research/gt3/iop_hostfs_peer.c`: existing MIPS-I handshake core now exposes a bounded one-record host-to-IOP receive operation. No more discarding host DATA after sending PONG. An unread previous record triggers fail-closed backpressure; host restart clears the old record. HostFS double-slot CRC/seq and nonce behavior retained.
- `research/gt3/iop_hostfs_ioman.c`: freestanding MIPS-I compilable IOP file-descriptor adapter. Accepts five IOP ioman operations (open, close, read, write, seek) for private `host:PINEGT3.TX` and `host:PINEGT3.RX` files. Enforces guest TX-only writes, 2,208-byte file extents, bounded retries for partial I/O, cleanup on boot failure. Requires **a future IRX** to bind imports and supply a fresh IOP boot nonce and a worker thread.
- `research/gt3/iop_gt3_rpc_wire.c`: freestanding C encode/decode of original-service RPC packets: PFIM (`0x4D494650`), PFIS (`0x53494650`), PFWE (`0x45574650`). PFIM control exactly 8 bytes or zero, PFIS frame exactly 124 bytes, PFIS reply exactly 992 bytes, PFWE STATUS/MESSAGE/RESET 76/12/0 bytes. Max 1,016-byte framed reply fits 1,024-byte HostFS DATA payload.
- `adapters/gt3/hostfs_rpc.py`: a host-side reference session over the *existing* `HostBridge` and `engines.ee_rpc_relay.RpcBus`. Two to eight distinct staged roots, original PFIM/PFIS request submission, PFWE callback queue, full 992-byte PFIS responses, one outbound record per guest until sequence-bound PONG/DATA. Session faults and closes on malformed traffic, overflow, lost host/guest epoch or delivery timeout.
- No modification to original GT3 ISO/IRX, game protocol declaration, hub/Cobra/card reader, or stock PCSX2 executable.

## Tests completed locally

- Existing compiled guest C peer tests plus new ioman and RPC tests: **43 focused tests passed** (verified against the local source tree).
- Broader local research-tree suite: **1,204 tests, 17 skipped, zero failures**.
- Independently cross-compiled all three C sources to MIPS-I relocatable ELF objects with LLVM Clang 17 compatible flags (`-target mipsel-none-elf -march=mips1 -mabi=32 -mno-abicalls -fno-pic -ffreestanding -O2`). These are **not IRX binaries**.
- In the compiled C + Python host tests, host-first and guest-first connections worked, so did host restart without guest reboot. Real bytes were copied from host into compiled C guest memory, held until consumed, and backpressure rejected overwrite. Two compiled peers sent PFIM control; the host routed PFWE MESSAGE to the other peer and returned PFIM completion. Both peers submitted PFIS initial mode-0 and subsequent mode-1 frames; each received a full 992-byte completion. This is **a simulation of the SIF boundary**, not a runtime SIF callback trace.

## Important remaining steps

1. Build a proper relocatable PS2 **IOP IRX** with `ps2sdk` / `srxfixup`, including valid import/export tables, IOP `_start` and lifecycle, a dedicated file-poll worker, and stable IOP boot nonce generation. A raw LLVM `.o` cannot be renamed into an IRX.
2. Implement original `PDI1394.IRX` ABI-compatible **PFIM/PFIS SIF servers** and outbound **PFWE STATUS/MESSAGE/RESET callbacks** with real SIF DMA alignment, IOP semaphore/thread rules, bounded cancellation and proven guest commit/ack semantics. Independently confirm original game status and control transitions.
3. Boot the replacement through the DA04 verified **data-only IOP loader** in an owned, disposable stock PCSX2 profile; verify both startup orders, reset/disconnect/restart, and original race telemetry. Only then qualify automatic install for normal users.

**Do not** enable production GT3 auto activation, replace an end-user `PDI1394.IRX`, or imply PINE/HostFS alone emulates original SIF RPC until item 2 is live-proven. C/Python wire receipt is not proof that GT3 actually consumed the callback.

## Reproducible commands

```sh
python -m unittest tests.test_gt3_iop_hostfs_peer tests.test_gt3_ioman_bridge tests.test_gt3_rpc_codec_c tests.test_gt3_hostfs_rpc -v
python -m unittest discover -q
clang -target mipsel-none-elf -march=mips1 -mabi=32 -mno-abicalls -fno-pic -ffreestanding -O2 -Wall -Wextra -Werror -c research/gt3/iop_hostfs_ioman.c -o /tmp/gt3-iop-ioman.o
clang -target mipsel-none-elf -march=mips1 -mabi=32 -mno-abicalls -fno-pic -ffreestanding -O2 -Wall -Wextra -Werror -c research/gt3/iop_gt3_rpc_wire.c -o /tmp/gt3-iop-rpc.o
```
