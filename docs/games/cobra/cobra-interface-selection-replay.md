# Cobra interface-selection caller replay

2026-12-06. Research-only offline model. Original EX and JP CBRLOAD hashes
verified by OriginalElf. No guest connection, writes, installation, or live
socket initialization. The original initialization tail starts at EX 0x25e1c4
(JP 0x25e344), after the earlier configuration result has been checked.
The replay stops at the success/error epilogue boundary. Native wrapper
instructions and alignment/capacity checks execute on bounded synthetic RAM.
Only the lower RPC service and bounded memcpy are modeled; stack values,
configuration token 7, interface identifiers, flags and address type are
fixtures, not a confirmed IOP ABI.

The original selector enumerates up to 256 interfaces, then queries
information selector 8 (four-byte value) for each until bit 0x2 is set.
The fallback operation 0x21 is only reached when that search fails;
0x22 is the corresponding later selection fallback. Their successful
response ABI is intentionally not modeled. The successful single-interface
path is 0x20, 0x08, 0x09, 0x32, 0x08, 0x09, 0x09. The second enumeration
precedes information selector 9 (16-byte address). Aligned request/reply
sizes are 64/64 for 0x20, 0x09 and 0x32, 64/1088 for 0x08, and 0/64
for the observed two-word fallback. The 0x840-byte native RX allocation
fits these envelopes. The fixture's zero results for 0x20 and 0x32 are
not proof of their native semantics or of complete prior configuration.

Both original revisions and both synthetic cabinet roles independently
produce native result 1, copy local and peer address records, write both
ports 8020, and publish flags 1 or 9 depending on role. The modeled address
record uses a type word of 1 and reversed IPv4 bytes for .20/.30; only the
caller's copy and last-byte change are proven, not the complete address ABI.
No role bit, port or address publication is forced by the test provider.

Twelve success scenarios (one interface, second eligible, 256th eligible),
twelve empty/ineligible scenarios, and 28 injected negative results
(one per RPC on the seven-request path) passed. All negative cases left
ports unopened. The maximum successful scenario exercised 517 requests.
Six new unittest methods and ten previous contract methods passed with
both local original ELFs (16 total, no skips or failures). Python compilation
passed. Full repo regression suite not run.

Reproduce using local original files:

    COBRA_EX_ELF=/private/ex/CBRLOAD COBRA_JP_ELF=/private/jp/CBRLOAD python -m unittest research.test_cobra_interface_replay research.test_cobra_native_socket_contract -v

Next: read-only capture of the earlier configuration result and selection
responses where possible; determine native socket-create/open envelopes
and independent mailbox lifetime ownership before any live handoff.
The offline success demonstrates a sufficient modeled interface contract,
not that the physical interface exists or the live failure's earliest
cause has been proven. No production Cobra, TC4 or reader changes.
