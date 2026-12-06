# Cobra compiled native RPC handoff candidate (offline only)

2026-12-06. Both original CBRLOADs recovered from the supplied CTA archive
memory-card files and verified against their existing SHA-256 pins. Temporary
prior runtime workspace was unavailable; direct clone failed with DNS error.
This additive candidate and test are independent of the previous Python replay
modules. Full branch regression and live execution were not performed.

Clang 17.0.0 MIPS3 little-endian builds produced 448-byte .text sections with
no unresolved relocations, for both revisions. Of the original 624-byte
routine footprint, 488 bytes are available before the first aligned candidate
control record. This leaves 40 unused code bytes, 128 bytes for two separate
64-byte records, and eight trailing bytes. No native RPC payload bytes are
reserved or overwritten. Geometry does not establish safe storage ownership.

EX compiled .text SHA-256:
da87205b6f148979acfa04ba88b7bb7568672142cf7670a07d0741a4ef6aa246
JP:
4042ce2ecd940c24e95fe18380adfd868f28cb1d54ee4dc7ed81777b45b534d3

The candidate accepts only synchronous requests with zero callback fields,
known TX/RX contexts, native service and capacity, equal original request
and reply buffer pointers, and aligned sizes up to 2112 bytes. It checks
the native semaphore handle, publishes one sequence after metadata, rejects
outstanding requests and rollover, and contains a bounded poll-count limit.
Original ELF instruction anchors verify the caller, native WaitSema and
SignalSema syscall wrappers and timed-wait prologue. The timed-wait routine
is modeled in tests; its real completion and timing are not established.
The current candidate must not be installed: a guest timeout followed by
a late host publication could race renewed native buffer use. A host
dispatcher, explicit cancellation/retirement contract, safe execution-state
proof, storage lifetime and cache/JIT coherency qualification are required.

Eight focused unittest methods passed with both exact local original ELFs,
including compiled instruction execution in a limited synthetic CPU for
both lanes, maximum envelope, zero-byte request, sequence progression,
invalid inputs, stale/fault/rollover, failed wait/sleep/signal and bounded
timeout. The interpreter restricts writes to its synthetic stack and selected
record. It is not a full MIPS emulator, does not model scheduler concurrency,
actual memory visibility or the physical IOP service, and uses synthetic
host acknowledgments. No guest writes or emulator launches were performed.

Reproduce with local originals, clang and llvm-objcopy:

    COBRA_EX_ELF=/private/ex/CBRLOAD COBRA_JP_ELF=/private/jp/CBRLOAD python -m unittest research.test_cobra_handoff_candidate -v

No installer or Windows gameplay launcher is included; current Cobra, TC4,
reader/printer and main are unchanged. Next: offline integrated dispatcher
and cancellation tests before any supervised disposable live handoff.
