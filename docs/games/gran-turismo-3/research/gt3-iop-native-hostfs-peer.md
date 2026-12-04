# GT3 DA06: compiled IOP HostFS peer protocol (not yet a replacement IRX)

This research component is an **independently compiled guest-side C transport core**, designed for PlayStation 2 IOP (MIPS-I), that interoperates with PiNE.LINK's existing Python HostFS bridge. It is **not** a compiled/installed `PDI1394.IRX`. Neither PFIM/PFIS/PFWE registration nor live GT3 gameplay using this code has been demonstrated.

## What is implemented

- `research/gt3/iop_hostfs_peer.c`: freestanding C11 with no heap allocation, dynamic imports, proprietary headers, guest executable writes, PINE calls, SIF callbacks, or emulator process management.
- One mailbox pair per GT3 player/slot; fixed **1,104-byte records**, two rotating slots per file, bounded **1,024-byte payload**, CRC32 + sequence + trailer for torn-write rejection.
- Nonzero 128-bit per-guest boot nonce, independent host nonce, READY / HELLO / HELLO_ACK / PING / PONG / DATA / CLOSE handshake with reconnection after host process restarts. This is **protocol generation separation**, not cryptographic authentication or proof of a PCSX2 VM reset epoch.
- Independent read/write callbacks for a future IOP `ioman` adapter; reads cover guest TX history *as well as* host RX. On a guest reboot, the peer recovers the prior maximum TX sequence and refuses unreadable/corrupt records rather than overwriting older high-sequence READY state. This was discovered by testing the C code rather than relying on the Python simulation.
- No change to existing `main` hub, GT3 staging, Cobra, card reader, game protocol declaration, or default activation.

## Build and reproducible tests

Cross-compile the **same C source** to a relocatable PS2 IOP MIPS-I object:

```sh
clang -target mipsel-none-elf -march=mips1 -mabi=32 -mno-abicalls -fno-pic \
  -ffreestanding -O2 -c research/gt3/iop_hostfs_peer.c -o /tmp/gt3-iop-hostfs-peer.o
```

No PS2 proprietary runtime/BIOS files are needed for this build. This is **not yet a loadable IOP module**, so never rename the object `.IRX` or substitute it for the original game's module.

Cross-language tests compile the same C source as a temporary native shared library and use `ctypes` IOP-style file read/write callbacks against the actual Python `adapters.gt3.hostfs_bridge.HostBridge`:

```sh
python -m unittest tests.test_gt3_iop_hostfs_peer -v
```

Observed local validation: **11/11 C-vs-Python tests passed**; **1,172 discovered research-tree tests, 17 skipped, zero failures**. These are not live EE/IOP multiplayer tests, and do not prove that HostFS runs correctly under a real IOP worker thread.

## Remaining integration gate

The IOP-facing wrapper must use `ioman` to open `host:` mailbox paths with read/write/seek, supply a verified fresh guest nonce, and poll the core from a non-blocking dedicated IOP worker (never block original PFIM/PFIS RPC handlers). The actual compatible `PDI1394.IRX` must register/respond to the game's original SIF **PFIM and PFIS** servers and issue outbound **PFWE** STATUS/MESSAGE/RESET callbacks. It needs original IOP ABI compliance and lifecycle qualification, not simply this transport object embedded in an arbitrary module.

The original PDI1394.IRX imports include `ilink` v2.02, `loadcore` v1.01, `sifcmd` v1.01, `stdio` v2.01, `sysclib` v1.01, `thbase` v1.01, `thsemap` v1.01, `vblank` v1.01, and exports `pdi1394` v1.01. This research source exports none of those services yet. Stock PCSX2's IOP HostFS code supports `open/read/write/lseek` under opt-in HostFS; see [PCSX2 IopBios.cpp](https://github.com/PCSX2/pcsx2/blob/master/pcsx2/IopBios.cpp).

Until real GT3 observes guest-side READY from a signed/verified replacement and authenticates its current game/VM lifecycle, **neither startup order is considered production-qualified for multiplayer**. Host-first and guest-first behaviors have been proven against *compiled C plus host Python*; automatic activation remains disabled.
