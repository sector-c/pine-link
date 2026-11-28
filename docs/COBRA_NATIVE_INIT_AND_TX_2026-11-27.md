# Cobra native initialization and continuous TX research
2026-11-27 (Phoenix time). Development branch only; no writable Cobra release qualification.

## Native initialization
EX scheduler 0x25D870, receiver worker 0x25DAF0, configuration 0x25DF60. JP equivalents 0x25D9F0, 0x25DC70, 0x25E0E0. The worker retries on configuration return zero. EX negative-return branches at 0x25DFB8, 0x25E13C, 0x25E1BC, 0x25E1D8, 0x25E1F8, 0x25E214, 0x25E23C precede the Lady role assignment at 0x25E2D4/0x25E2DC. JP equivalent role assignment 0x25E454/0x25E45C. These paths explain why persistent selector 1 is not sufficient.
NETCNFIF binds service 0x80001101. EX bound field 0x4873FC, RPC server pointer 0xC50FE4, semaphore 0x487400, packet pointer 0xC50FC0; independently checked JP data fields +0x200. INET, NETCNF, NETCNFIF, INETCTL and AN986 modules recovered from both dongles are byte-identical between revisions. Stock PCSX2X6 0.2.22 USB registry has no UE PCB device implementation. This is a lead, not proof of the specific failing RPC.
Both fresh JP and EX pairs reach receiver thread 11, bound=1, server=0xC0060 and transient RPC activity, while ports remain zero and flags stay 1 on both roles. The binding itself works. Shared RPC buffer snapshots cannot distinguish a request from its return reliably; exact failing configuration call remains unresolved.

## Running VM packet ownership
Stock PINE reads and writes are performed sequentially outside the emulated CPU thread; batching is not a guest-atomic transaction. EX receiver 0x1D1DD0 checks native completion flags, then clears RX header bytes at 0x1D1F30 and 0x1D1F34 before reading subsequent fields at 0x1D1F38 and 0x1D1F40. Empty header is therefore insufficient as an RX ownership fence. EX context counter increments at 0x1D1D08 before later dispatch; not a completed receipt fence. Do not equate counter advancement or a header clear with completed payload consumption. No live packet publication was attempted in this session.
The new TX sampler compares two payload reads and three metadata observations, checks revision/header, mode, size, pointer and big-endian header counter = context counter +1 modulo 65536. This is a best-effort consistency filter, not an atomic snapshot, delivery proof, or permission to write. ABA remains possible.
Next design gate: demonstrate a guest-cooperative ownership handoff or emulator CPU-thread-synchronized publication, including completion, backpressure, generation/session handling and reset recovery. No choice of production mechanism yet. Do not force the Lady bit or register writable JP/EX profiles merely to make LINK appear.

## Live observations
Stock Linux PCSX2X6 0.2.22, independent cold boots, isolated writable copies with prepared SRAM, local Unix PINE, no frame stepping, save states, runtime writes or input injection. Observations taken with actual local PINE read client and exact new diagnostic modules. Each pair sampled through ~48 s from launch; TX only attempted once a source was observed. All processes stopped.

| Revision | Scalar rows | TX attempts | Consistent | Rejected | Final PCB1/PCB2 counters | Final flags |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| JP | 2803 | 1090 | 1055 | 35 | 1136/1113 | 1/1 |
| EX | 2832 | 1171 | 1101 | 70 | 1259/1252 | 1/1 |

JP sample states: bound/no active RPC observed 1085, active RPC observed 3, worker not observed 2. EX: 1168, 1, 2 respectively. These are noncoherent scalar samples, not counts of RPC calls.
Earlier JP runs: 464 scalar rows, 320 source rows with header counter relation matching; second trace 1832 rows, 1117 bound observations.
Local trace SHA256 (raw traces not committed):
- JP initial: b00b828da4b56c94f8b29308ec76ad74bfb403b9646a880f25fae316de3455c2
- JP bind: 6421b05f782d7bd4d93d2155d0e2f6f06b07609e0c3840ea5c7c32cebee90f3d
- JP sampler: 9804b3c7d0b0c71c86a303406579fc450171a8f12af83361aca761e2d9d9903b
- EX sampler: 3eb434733ef66d3d97ce807f513a9cbdd9e9e20198d95afe7e8f008b98a8a639

## Reproduction and focused tests
Use an already running, recognized local Cobra instance, with no other PINE writer:
```sh
python cobra_observe.py 28011 --samples 200 --interval 0.05
# Linux Unix socket path can replace 28011.
```
The command reports JSON metadata, TX hashes and consistency counts, no raw payloads. It aborts on unknown revision or failed diagnostic fingerprint. This command's unit tests exercised the observation function; the live harness used the same sampling modules, not this CLI.
18 focused tests passed in a locally reconstructed subset, including 10 new diagnostic, TX and CLI tests and 8 existing SRAM/codec tests. Full repository clone blocked by DNS, full suite not run. Eight additional diagnostic instruction anchors independently checked against original executables.
Original SRAM, CHD, and both dongles rehashed unchanged; no proprietary binaries committed. No native LINK, packet delivery, JP cooperative gameplay, EX continuous relay, Windows qualification or release claim. Draft PR remains open.
