# Cobra native interface request attribution

2026-12-06. Follow-up to cobra-native-configuration-live.md. Read-only
isolated EX and JP cold boots, each bounded to 32 seconds, using the
same original assets and stock PCSX2x6 v0.2.22 Linux as before.
Exact local original ELF hashes and PINE client blob rechecked.
Each revision was observed alone at native role 0. No guest memory
writes, patched instructions, relay, socket creation or gameplay.

The RX context's +0x38 value 0x20 is a bind parameter, not an operation
identifier. Inspecting the active descriptor and matching its owner,
request ID, pointer, service command and response buffer identifies
operation 0x21 instead. The observer re-read the context after reading
the descriptor and discarded inconsistent samples. These are still
non-atomic sampled observations, not a complete RPC trace.

Both runs completed normally. EX: 265 samples, 192 bound, 115 matching
active descriptors, 77 negative-result samples. JP: 261 samples, 189
bound, 115 matching active descriptors, 74 negative-result samples.
Four request IDs per revision were observed active with operation 0x21
and then retired (context active pointer zero) with the same ID and
buffer result -544. One additional request per revision remained
incomplete and is excluded from the completed count. Request IDs are
per boot, not global. Both RX contexts still had 2112-byte capacity,
the configuration bind-success flag remained 1, handles -1 and ports 0.

Static original EX code at 0x25aeb0 invokes common wrapper 0x25ae20
with operation 0x21; corresponding JP locations are 0x25b030 and
0x25afa0. EX selection wrapper 0x25b100 first calls 0x25aef0, and
calls 0x25aeb0 if that selection returns negative. The initial selection
enumerates interfaces (0x08) and checks interface information (0x09).
JP has corresponding selection code at 0x25b280. The observed 0x21
descriptor has zero request bytes and a 64-byte aligned response.
Thus the failing fallback request is identified, but it may be
preceded by an earlier unsuccessful enumeration or selection. The
exact semantic meaning of -544 and upstream cause remain unproven.

The read-only offline trace checker was run on both private traces;
it produced the committed summary, with eight completed failing
request cycles and two incomplete ones. The source compiled. Raw
traces remain private. No full regression suite, dedicated synthetic
checker tests, full-media before/after hash, PCB2 qualification, or
live provider installation was performed. All test processes exited.

Next: inspect the original interface enumeration and selection response
contract, establish which earlier operation or missing interface drives
the fallback, and model this offline before considering a replacement
provider. Preserve the native configuration service where supported.
Independent mailbox ownership remains unresolved. Do not treat this
observation as installation authorization. Production Cobra and TC4
remain unchanged.
