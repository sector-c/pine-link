# Cobra native socket caller qualification and Windows preflight

Scope: static, exact original EX/JP CBRLOAD wrapper and caller-window replay.
No emulator launch, guest writes, installed shim, actual socket or gameplay.
The earlier interface replay is a separate fixture; these tests seed synthetic
ports and handles and do not execute the entire game startup in one run.

## Results

- Native socket create operation 0x01: aligned 128/64 bytes. The caller
  zeroes its 64-byte socket structure, supplies local port 8020 and leaves
  remote address zero. The wrapper prefixes a zero word.
- Open 0x02 and close 0x03: 64/64 bytes; timeout argument -1.
  The original create caller returns the handle only on successful open.
  A failed create returns -1 without opening; failed open calls close
  before returning -1. Close-failure and full worker restart not qualified.
- Send 0x0e: aligned (36+length)/64, receive 0x0d: 64/(28+capacity).
  Both use native timeout argument 1000; units not established.
  8188 byte-exact positive send/receive wrapper transactions cover each
  length 1..2047, both directions and revisions. Another 4096 cases cover
  receive capacities 1..2048 on each revision; each receives one byte.
  Every wrapper receive checks that bytes after the returned length stay
  unchanged. 2048-byte incoming datagrams were not qualified end to end.
- Separate TX and RX context windows were executed in 24 native caller
  slice cases (six source lengths, two roles, two revisions). Native TX
  writes the zero prefix and additive checksum, then sets bit 0x20 on
  matching send length. RX publishes primary staging bit 0x10 and resets
  the seeded timeout counter to zero. TX sends nothing when the counter
  is ten. These slices seed initial flags/state and do not run entire
  worker threads, occupied RX staging, or native game-level dispatch.
- TX initialization/termination operations 0x1e/0x1f use 0/64 envelopes.
  The post-close operation 0x33 uses 64/64 and a zero request word.
  Their modeled zero results do not establish physical IOP semantics.
- No native timeout duration, concurrency, reset, phase-89, or peripheral
  coexistence is qualified. The model tests sequential calls on synthetic
  memory; an empty receive is not completed with a fabricated success.

24 focused unittest methods passed, zero skipped or failed, using both
exact original files; includes two host-independent Windows snapshot tests.
The tested interface replay, native contract, ELF audit, arcade_profiles,
pine_sol and windows_direct blobs match branch. Local Windows backend
source is from an older snapshot; actual Windows backend execution and
full repository regression tests were not performed.

## Remaining installation blocker

The original EX RPC envelope at 0x259a98..0x259d08 and JP at
0x259c18..0x259e88 each occupy 624 bytes. A direct-branch/J/JAL scan
of executable load segments found one external direct call to the
entry per revision and no direct external target into the interior.
A raw aligned-value-independent search found zero literal little-endian
entry address occurrences. This is evidence for investigating the routine
footprint as a possible independently owned metadata region, not proof
of absence of indirect calls, code aliases, DMA or emulator/JIT hazards.
It is not authorization to overwrite code or reserve data there.
Native RPC buffers are fully occupied at maximum length. A live
metadata allocation, exact cold installation window, compiled handoff
and dispatcher must be qualified before a writable gameplay experiment.

## Optional Windows read-only preflight

The new module is deliberately not a relay. Use two independent
disposable portable profiles of the SAME revision, complementary
native PCB roles and local PINE slots 28011 and 28012. Close Start.cmd
and other PINE clients. Cold boot both cabinets normally; when both
are in attract mode, from the repo root run:

    python -m tools.cobra_native_windows_observe 28011 28012 --revision EX --seconds 30 --output cobra-native-preflight.jsonl

For JP use --revision JP and a new output filename. The output file
must not exist. The existing Windows read-only pinned-pair admission
checks distinct process generations and the observer rechecks original
fingerprints before and after fixed context reads. Complementary stable
roles required. Non-atomic observations; no descriptor attribution,
installation or network support implied. The command does not launch
or stop the user-owned emulator processes. No reset/load state while
observing. Close both cabinets manually afterward. The CLI itself has
not run on Windows. This is a preflight, NOT the requested full-stage
gameplay test; do not use existing Cobra beta launchers to claim the
new socket implementation was exercised.

Offline reproduction:

    COBRA_EX_ELF=/private/ex/CBRLOAD COBRA_JP_ELF=/private/jp/CBRLOAD python -m unittest research.test_cobra_socket_replay research.test_cobra_interface_replay research.test_cobra_native_socket_contract research.test_cobra_native_windows_observe -v

Production Cobra, reader/printer, TC4 and main unchanged.
