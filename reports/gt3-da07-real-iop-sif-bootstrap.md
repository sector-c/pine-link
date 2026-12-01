# GT3 DA07: stock PCSX2 loaded a new IOP module and accepted native PFWE STATUS

**Research-only, 2026-11-30/2026-12-01.** This is not a completed original GT3 multiplayer relay and does not enable any production writes or automatic module replacement.

## Live results

A separately compiled MIPS-I `PDI1394.IRX` replacement was loaded by the original GT3 USA v1.10 disc's own data-only IOP loader on **unmodified stock PCSX2 2.9.129** in a disposable private profile. It registered an independent `pdi1394` export v1.01 and original `PFIM` (`0x4D494650`) and `PFIS` (`0x53494650`) SIF services with dedicated `sceSifSetRpcQueue`, `sceSifRegisterRpc`, and `sceSifRpcLoop` workers. The original EE driver bound both clients and created its link object. A separate real IOP worker opened the private `host:PINEGT3.TX/RX` files and ran the previously verified PiNE.LINK nonce-handshake. Both host-first and GT3-first boot order, and a host-process restart while leaving the guest running, completed on live emulator processes.

The first attempted outbound `PFWE` STATUS (`0x45574650`, selector -1) returned from `sceSifCallRpc` but sent a malformed buffer: the first `P` byte was present and the rest zero. IOP-side, CRC-checked RAWB/RAWI diagnostics proved the SOURCE buffer was malformed, so merely checking the SIF return code was not sufficient. A global constant variant independently failed to establish the HostFS handshake. A **76-byte explicitly initialized stack-resident status buffer** passed the live test, with no new emulator or EE executable patches.

Read-only PINE memory confirmed in the original running game:

| EE address | Value | Source |
|---|---|---|
| `0x004AB1F8` | `0x454E4950` | GUID starts ASCII PINE |
| `0x004AB238` | `1` | One real local node |
| `0x004AB23C` | `1` | Node mask `0x01` |
| `0x004AB140` | `0xAC1DCAFE` | Native EE driver magic |
| `0x004AB260` | `0xDEADBEAF` | Native EE driver second magic |

The genuine Arcade > i.LINK Battle menu, previously returning immediately because node count and mask were zero, **now displays the game's i.LINK Battle Settings page with Console ID 1 and Compete/Broadcast choices**, all while the original host handshake remains connected. No second node is invented by this test. Trying to continue without a second console and real PFIM message relay still returns to Arcade; we do NOT claim a game session or completed race. A PFIM selector `0x40000000` (original reset path) was observed during exit, but the experimental neighbouring SIF counters remained zero and cannot be trusted until independent validation.

## Static reverse-engineering result

The original `T013 ArcadeControl::runConnectPage` executes `sendKey()`, `pdi1394_get_status()`, `pollKey() == status.nodeCount`, `updateTopology()`, and `recvByte()`; it exits if topology is absent. The next original `runWaitOtherPage` waits for barrier and state exchange. This explains why an authentic node-status callback unlocks the settings page but is not sufficient for multiplayer. Original binary code and PS2SDK SIF API signatures confirm the PFIM/PFIS/PFWE split. Sources: [original game decomp T013](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/game/menu/arcade/T013_arcade_ilink.cpp), [PS2SDK SIF RPC](https://github.com/ps2dev/ps2sdk/blob/master/iop/system/sifcmd/src/sifrpc.c), [PS2SDK loadcore](https://github.com/ps2dev/ps2sdk/blob/master/iop/system/loadcore/src/loadcore.c).

## Code and validation

The underlying experimental source, MIPS assembler import table, linker, IRX packaging experiment, local tests, screenshots, stock PCSX2 logs, and JSON traces are retained in the DA07 evidence archive provided in the conversation, excluding the user-owned copyrighted original ISO/IRX. This repository report is intentionally evidence-only: the experimental IRX packer is not production-qualified and **must not be auto-installed**. A local research-tree test run including the independent smoke/build tests completed **1,229 tests; 17 skipped; 0 failed**. No fresh CI on a merged GitHub commit is claimed.

## Engineering target

Carry the existing tested `research/gt3/iop_gt3_sif_proxy.c` and `adapters/gt3/hostfs_rpc.py` over the now proven real SIF services, with exact request/reply completion, generation-bound STATUS/MESSAGE/RESET callbacks and two independently connected actual IOP nodes. Qualify MIPS relocations with PS2SDK-style build tooling, prioritize observable PFIM 8-byte key exchange and `runWaitOtherPage` barrier, then 992-byte PFIS replies and two-console gameplay. No standalone external end-user app or modified PCSX2 build should be needed.
