# EXP-LINK-006 — Cobra automatic-startup readiness foundation

Status: development branch only. This is **not yet a playable automatic multiplayer engine**.

## Source verification

The supplied seven-volume CTA-Decomp archive, research-index ZIP and runtime-capture ZIP were inspected directly. Original NM00021 CBR2.ps2 and CBR1.ps2 images were parsed independently with the preserved PS2 memory-card FAT extractor; the recovered CBRLOAD ELFs match the immutable PiNE.LINK fingerprints:

- CBR2 EX: 61876aaebfd02ad8793ac9b887ee01432d91e8f47c896d5e50e8678fa8f34e89
- CBR1 JP: 1ff83980f604e51e3ededc036f7006bc17c60a3a6c2da18b5cc438e75af04e39

Five independently selected original instruction sites per revision were checked byte-for-byte in the recovered ELF using little-endian 32-bit decoding. In EX, 0x25e2a0 reads cabinet selector 0xcf4e1c, 0x25e2d4 ORs Lady bit 0x08, 0x25e2dc writes flags 0xc741bc, 0x25e2e0 loads port 8020 and 0x25e2f4 writes peer port 0xc741a4. The equivalent JP sites are 0x25e420, 0x25e454, 0x25e45c, 0x25e460 and 0x25e474, with a +0x200 **network data** relocation; this is not a universal executable relocation.

The source of the supplied stock PCSX2X6 v0.2.22 PINE server was inspected directly. Its opcodes 0x00 through 0x0f provide memory reads/writes, metadata, save-state scheduling and status; **none controls VM pause, resume, or single-frame advance**. PINE operations do not provide a coherent two-VM snapshot or atomic cross-emulator write. Thus the existing paused-frame experimental relay cannot be safely changed into an unattended live relay just by calling it from the supervisor.

The runtime-captures ZIP contains screenshots, not the historical paired Cobra link checkpoints or current live VM sessions. No live EX/JP pair was attached in this development pass.

## Changes

- Added engines/cobra_startup.py: a read-only native readiness inspector and cross-scan monitor for the two existing immutable EX/JP fingerprints.
- Once existing arcade discovery has verified matching revisions and complementary cabinet assignments, the supervisor inspects running states, native role bits, inactive native socket/port state, source/destination buffer pointers, RX ownership, U1 source header and native packet counters.
- Two successive polls must show forward counter movement on both VMs before reporting native-source-active. This is **producer readiness**, not proof of receiving peer packets.
- Standard pine_link.py now reports Cobra startup readiness without importing or activating a writable relay. Retail TC2/TC3, research GT3, existing observers and research frame-relay semantics stay unchanged.
- Added seven synthetic tests covering EX/JP relocation, active source progress, uninitialized/paused state, active native transport, stalled/reversed counters, aliased endpoints, unknown profile and signature drift. The new module and tests passed in a local reconstructed dependency harness; the full repository regression suite, live launcher, Windows and emulator qualification were **not** run.

## Remaining release blockers

1. Automatic cabinet assignment: the original init reads selector *and* sets role flag/network values. A hot selector write alone is not equivalent to native initialization. Do not patch it blindly.
2. Continuous native packet exchange under running VMs: must establish a defensible ownership/scheduling strategy, bounded retries, and failure containment. The previous paused relay required frame-controlled host stepping.
3. Distinguish original transport failure from game-layer readiness; no synthetic completion writes should run automatically before a live-qualified engine exists.
4. Native LINK: ON 2 after genuinely fresh boot with no save states or manual initialization, real cooperative menus and gameplay, interrupted/loading transitions, reset/disconnect recovery.
5. JP->JP native link qualification, Windows stock-build tests, timing/latency measurements and full tests.

No game files were changed or committed. The new startup inspection contains **zero PINE write calls**. Automatic multiplayer remains disabled on both revisions until a tested engine and cabinet setup are available.
