# Gran Turismo 3: A-Spec — US 1.10 static research

Research checkpoint: 2026-11-27. Status: **static analysis only, not supported at runtime**.

## Scope and identity

Target PBPX-95503, version 1.10 (NTSC-U Racing Pack); bootstrap word-XOR checksum 8AA991B0. Proposed profile filename: `gt3.u.110.protocol`. Proposed stable ID: `polyphony.gt3.usa.1.10`. Proposed engine: `ee-rpc-relay-v1`. These names are reserved design choices, not registered functionality. No profile is placed in protocols/ until engine and schema are validated.

Inputs were user-supplied SYSTEM.CNF, PBPX_955.03, CORE.GT3, PDI1394.IRX, ILINK.IRX, LIBPDI.IRX and IOPRP224.IMG. No proprietary files or extracted game images are included. The companion JSON records their SHA-256 fingerprints.

CORE.GT3: 887311 bytes; raw DEFLATE body 2437879 bytes; one load section at 0x00100000 of 2437603 bytes, entry 0x00100008, flags 0x0101. Its embedded modulus/signature passes the documented SHA-512 payload check with exponent 66001. This is consistency with the embedded key, not independent publisher authentication. The bootstrap word-XOR checksum agrees with the expected PCSX2 CRC, but live PINE identity has not been observed.

## Evidence classification

- Directly reproduced: container decoding, embedded signature check, file hashes, bootstrap word-XOR, 14 EE instruction words and 8 IOP text-relative instruction words. The verifier was rerun on all seven original files and reproduced the recorded JSON exactly.
- Corroborated interpretation: EE call site and immediate values for frame size, send/receive buffers, exchange function, frame handover and context references; IOP instruction pairs for RPC identifiers and frame dimensions.
- Reference-derived: complete structure/member meanings, function names, topology semantics, command meanings and RPC completion behavior below are from the public 1.00 decompilation, with selected anchors checked against 1.10. Matching anchors do not prove complete binary equivalence. IOP handler offsets and the response constants are prior static-analysis findings, not covered by the 22-anchor verifier.
- Proposed only: hook boundary, virtual topology, engine implementation and support for multiple consoles. No runtime guarantees.

## Native communications

GT3's EE-side driver communicates with PDI1394.IRX on the IOP, which uses ILINK.IRX. The candidate boundary is the EE-facing RPC service, not the Time Crisis ring buffer.

| RPC | ID | Role | IOP text-relative handler (candidate) |
|---|---|---|---|
| PFIM | 0x4D494650 | Control messages | 0x588 |
| PFIS | 0x53494650 | Frame exchange | 0x388 |
| PFWE | 0x45574650 | IOP-to-EE callbacks | Outgoing |

The control payload is 8 bytes: high nibble of byte 0 is command, low nibble group, then 7 data bytes. Reference commands: 0x10 data/state, 0x20 byte exchange, 0x30 barrier, 0x40 session key. PFWE status event (-1) copies a 76-byte topology block; message event (-4) delivers a channel word and 8-byte message. Reference queues are semaphore-protected, 8 channels, a 32-element pool, at most 4 messages per channel.

PFIS exchanges one 124-byte (0x7C) outgoing frame and returns an eight-slot 992-byte (0x3E0) aggregate. The frame function selector encodes mode and sequence (reference: 0x80000000 | mode << 27 | masked sequence). The reference includes busy, resend, special response markers (0xAC1DCAFE and 0xDEADBEAF), normal and command exchange paths. The last byte of each race frame is used for pause (0x81) and end (0x80) commands. The original game synchronizes car/course/options before racing and hands frames to the game through semaphores. Copying payloads alone cannot establish RPC completion or wakeups.

## EE address map (1.10 candidate/anchor-corroborated)

| Address | Meaning |
|---|---|
| 0x004AB140 | Driver context |
| 0x004AB1A8 | PFIM client (context +0x68) |
| 0x004AB1D0 | PFIS client (+0x90) |
| 0x004AB1F8 | Status block (+0xB8) |
| 0x004AB238 | Node count (status +0x40) |
| 0x004AB23C | Node mask (status +0x44) |
| 0x004AB268 | Message queues |
| 0x00352CB4 | Session state |
| 0x00352CB8 | Driver object pointer |
| 0x00352CC0 | Exchange sequence |
| 0x002E9910 | Game incoming frame collection |
| 0x002E9CF0 | Game outgoing frame |
| 0x0049ED40 | Driver incoming frame collection |
| 0x0049F140 | Driver outgoing frame |

Reference function entry points: init 0x0026E3E0, bind 0x0026E530, callback server 0x0026E5C0, send message 0x0026E888, exchange 0x0026E938, get status 0x0026EE38, message push 0x0026F060, topology update 0x0026F660, session step 0x0022CE70, frame handover 0x0022D0F0, pre-race exchange 0x0022D3C0. Names and full boundaries are not all independently verified.

Selected original words reproduced by the verifier:

| EE address | Word | Interpretation |
|---|---|---|
| 0x0026E5D0 | 0x2453B140 | Context address low half |
| 0x0026E648 | 0x0C09BC18 | Call to message push |
| 0x0026E9FC | 0x240A03E0 | RPC reply length |
| 0x0022D050 | 0x2484F140 | Outgoing buffer low half |
| 0x0022D054 | 0x24A5ED40 | Incoming buffer low half |
| 0x0022D058 | 0x2406007C | Outgoing frame length |
| 0x0022D05C | 0x0C09BA4E | Call to exchange |
| 0x0022D158 | 0x246503E0 | Aggregate frame length reference |

All 22 words, including IOP RPC identifier and size anchors, are in [verification JSON](gt3-us-110-verification.json). IOP offsets are relative to module .text, never absolute runtime addresses.

## Design direction and gates

The status block contains eight 64-bit GUIDs (offset 0), node count (0x40), node mask (0x44) and an additional status word (0x48). The reference sorts GUIDs to establish common player ordering, while local IOP node index 0 refers to self. Proposed two-peer topology: A sees [GUID A, GUID B], B sees [GUID B, GUID A]; both sort to the same player order. Extend existing virtual_nodes.py only if necessary; do not assume bus IDs and local frame slot indices are interchangeable.

The proposed EE RPC relay should preserve native game behavior by transporting actual control messages and sequence-matched frame collections. A guest-side mailbox/hook is a hypothesis, not an approved patch. Stock PINE memory access lacks atomic compare-and-write, guest thread execution control and coherent frame snapshots; investigate safe guest instruction interception, cache/JIT behavior, RPC completion, semaphores, and rollback before any runtime writes.

- [x] Collect original revision files and reproduce static anchors.
- [ ] Complete IOP PFIM/PFIS/PFWE handler, control selector, status and error/retry analysis.
- [ ] Confirm 1.10 structure layouts and synchronization semantics beyond anchors; derive exact hook signatures, safe storage and reversible lifecycle.
- [ ] Read-only stock PCSX2 discovery: verify actual PINE identity, initialization and runtime structures, without forcing readiness.
- [ ] Design/test isolated virtual topology, local/global slot mapping, control forwarding and sequence/command/resend state machine (synthetic tests first).
- [ ] Establish safe interception/completion and fail-closed cleanup on disconnect, reset or game change; prove stock PCSX2 feasibility.
- [ ] Implement and validate named engine/schema, then add `gt3.u.110.protocol` only with verified addresses and guards.
- [ ] Verify two-console LINK discovery and native pre-race synchronization; complete a race and test pause, restart, disconnect and restoration.
- [ ] Consider larger node counts only after reliable two-console gameplay. Existing CLI/engine remains two-console; LAN remains deferred.

No emulator was launched in this static investigation. No guest memory writes, playable support, cross-revision compatibility or full race qualification are claimed.

## Reproduce

With Python 3.10+ and the seven extracted original files in a private directory:

```text
python tools/verify_gt3.py /path/to/extracted-files
```

Run without Python's -O flag (the retained research utility uses assertions). The utility reads files and emits JSON; it does not connect to an emulator or write game memory. Compare its output to [gt3-us-110-verification.json](gt3-us-110-verification.json). A passing result checks the documented static anchors, not gameplay. Keep original binaries out of version control.

## External research references

Used as interpretive references; no third-party decompiled source is incorporated into the runtime:

- [CORE.GT3 container](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/tools/gt3image.py)
- [EE RPC routines](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/engine/pdi/pdi1394_rpc.c)
- [RPC structure definitions](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/include/engine/pdi/G003_pdi1394_rpc.h)
- [Node management](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/engine/pdi/T541_pdi1394.cpp)
- [Race session](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/engine/system/T473_link_session.cpp)
