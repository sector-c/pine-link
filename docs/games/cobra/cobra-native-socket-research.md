# Cobra native LIBNET service investigation

Status: static research only, opt-in branch; no executable modifications, guest
memory writes, emulator launches or change to the current Cobra relay. Base:
3c7f5328550b8033ef18dfea4b6d7995b1ec4634.

## Verified originals and shared components

Local user-supplied original dongles were inspected. The three executable
SHA-256 values are:
- CBR2 EX: 61876aaebfd02ad8793ac9b887ee01432d91e8f47c896d5e50e8678fa8f34e89
- CBR1 JP: 1ff83980f604e51e3ededc036f7006bc17c60a3a6c2da18b5cc438e75af04e39
- TC4LOAD: eae3aed7d74462857b7fe0338beed93979a47aa6d5f4dafa4f9c4ef4096d415c

AN986, NETCNF, NETCNFIF, INETCTL, MSIFRPC and LIBNET match byte-for-byte
across all three; INET matches between Cobra revisions but not TC4.
Nine EE LIBNET wrapper windows (346 instructions) match across all three
when absolute J/JAL target fields alone are ignored. This establishes
marshalling similarity, not identical call destinations or service behavior.
The underlying RPC envelope differs in address constants and call targets.

| Wrapper | TC4 | EX | JP | Instructions |
|---|---:|---:|---:|---:|
| Interface event | 2d9d50 | 25b1c8 | 25b348 | 30 |
| Interface information | 2d9368 | 25a7e0 | 25a960 | 42 |
| Address-to-name | 2d8c20 | 25a098 | 25a218 | 38 |
| Name-to-address | 2d8b60 | 259fd8 | 25a158 | 47 |
| Create | 2d8d80 | 25a1f8 | 25a378 | 28 |
| Open | 2d8df0 | 25a268 | 25a3e8 | 18 |
| Close | 2d8e38 | 25a2b0 | 25a430 | 18 |
| Send | 2d9108 | 25a580 | 25a700 | 57 |
| Receive | 2d8f48 | 25a3c0 | 25a540 | 68 |

EX underlying envelope at 0x259d08 calls 0x259a98. JP corresponding
envelope at 0x259e88; do not assume arbitrary uniform code relocation.
Compare earlier reports/cobra-ex-link-static.md for the native transport map.

## Native ownership and capacity (new static findings)

Both EX and JP call the native LIBNET bind with 0x840-byte capacity, unlike
TC4's 0x800. EX TX bind at 0x25d3c8 and RX bind at 0x25db20; JP at
0x25d548 and 0x25dca0. EX bind routine at 0x25ac10 uses service 0x80001201.
This is not live confirmation that binding succeeded.

| Native allocation | EX | JP |
|---|---:|---:|
| TX RPC context | c73080 | c73280 |
| TX RPC buffer | c730c0 | c732c0 |
| RX RPC context | c73900 | c73b00 |
| RX RPC buffer | c73940 | c73b40 |
| End of RX RPC buffer (exclusive) | c74180 | c74380 |

The two context+buffer allocations are adjacent. Native address structures
follow RX immediately. Do not assume unallocated space between them. TX and
RX are independent; the configuration path uses the native context passed
by its caller, not necessarily a separate TC4-style interface lane. Establish
all effective context lifetimes, semaphore ownership and buffer capacities
read-only before designing the runtime handoff.

Native send (EX call 0x25d5d4, JP 0x25d754) uses variable length L+1,
with L clamped to 0x7fe in EX (historical static report). Native receive
(EX 0x25dc0c, JP 0x25dd8c) requests 0x800 bytes. Both caller paths pass
timeout argument 1000, not TC4's 500. The wrapper sends 36+length bytes
and reserves an 8-byte reply; receive sends 16 bytes and reserves
28+capacity bytes. The native envelope rounds each to 64-byte alignment.

| Operation | Largest modeled request | Largest modeled reply |
|---|---:|---:|
| Send 2047 bytes | 2112 | 64 |
| Receive capacity 2048 | 64 | 2112 |

Both exactly fill the allocated 0x840-byte buffer. TC4's mailbox at
buffer+0x780 and its 0x740 envelope limit cannot accommodate Cobra's
full range. A new independently owned metadata allocation would be
required; neither a free address nor an installation mechanism is qualified.
Do not put metadata inside the native RPC data region.

## Service differences

- Native EX socket create caller (0x25e330..0x25e3fc) zeroes a 64-byte
  structure, sets local port 8020, leaves remote address zero, and calls
  create/open. TC4's current provider expects a nonzero modeled peer address
  on create. The Cobra caller must be supported on its own terms.
- EX native configuration copies the returned local address structure to
  the peer address, then changes byte 4 to 30 or 20 based on native role
  selector. TC4's opaque address fixtures cannot be reused blindly.
- EX configuration includes operation 0x32 (wrapper at 0x25aac0), outside
  the current TC4 service contract; capture the complete startup operation
  sequence, sizes and results before modeling it.
- Native receive failure branches at EX 0x25dd3c and JP 0x25debc explicitly
  recognize return -500, increment and cap a counter at ten, and handle
  pending alternate receive staging. Send has a counter gate. Timeout
  semantics and time units still need live qualification; do not invent
  a success return for an empty queue.
- Native original send path adds its checksum and publishes its own
  send-success flag on matching returned byte count. Receive path copies
  its own staging data. Target is to retain those responsibilities in game.
- The special EX phase-89 game-layer handshake race remains an independent
  qualification gate; a native socket transport might not fix it.
- Reader/printer UART services are distinct; retain existing support and
  prove coexistence with any future network service candidate.

## Next gates

1. Verify stock EX and JP live context capacities, role selectors, bind
   state and startup operation sequence with read-only observation.
2. Model variable datagrams, local-only paired socket lifecycle, timeouts,
   and Cobra-specific initialization offline; replay original caller/wrapper
   instructions rather than forcing flags or fabricating game frames.
3. Establish an independently owned metadata region and cold installation
   boundary (not established by this report).
4. EX live qualification: original assets, native sockets, byte-exact packets,
   no direct game-layer RX publications or synthetic success flags.
5. EX phase-89, full Area 1 and entry into Area 2; continue/dropout/rejoin,
   then JP repeat and reader/printer coexistence.
6. Windows qualification and explicit beta integration only after the
   above. Keep the current production path and TC4 unchanged.

No original executable or driver bytes are committed. The findings were
obtained by static ELF comparison and disassembly. This is a feasibility
checkpoint, not proof of native socket operation or a replacement engine.
