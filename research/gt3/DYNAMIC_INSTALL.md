# Dynamic GT3 installation: research checkpoint

Scope: original GT3 USA v1.10 (PBPX-95503, 8AA991B0), local stock PCSX2. This branch is experimental and must not activate GT3 in the production registry.

## Reported live evidence (not independently reproduced here)

- Native page manager transitions from `ar/top` to `ar/connect`; countdown starts at 540 frames and times out normally without nodes.
- Original heap base 0x004B2C10. Native allocation returned 0x01D205C0 (64-byte aligned, 4096 bytes), with allocation marker 0x504C4131.
- A 64-byte routine in that allocation executed with marker 0x504C4132.
- Callback and temporary buffer restored; allocation returned to the native free list; 17/17 original instruction words matched; menu reentry and clean exit reported.
- The initial bootstrap used an inactive race-frame buffer. Empty contents alone are not proof of exclusive ownership. The full adapter was not installed.

## Open gates

1. Retain exact proof script, assembly, identity, callback discovery and repeatable traces; distinguish observed pointers from stable revision anchors.
2. Eliminate dependence on fixed mailbox addresses and module-global layout mutation. Test independently allocated arenas in multiple endpoints.
3. Establish a supported, reversible boundary for native RPC routing. The modified-core proof replaced eleven direct call sites, suppressed physical callbacks, and started a worker at binding. A menu callback alone does not replace these pathways.
4. Qualify worker shutdown, pending replies, menu exit, emulator reset and host disconnect before claiming hot removal.
5. Repeat with stock PCSX2, unmodified media, no PNACH, two consoles, a full race and clean reentry; qualify larger sessions separately.

Do not distribute game binaries or claim stock-image gameplay from the allocation marker alone.

## Development branch validation

The mailbox host now accepts a separate validated layout for every endpoint. The legacy launcher passes its old fixed layout explicitly instead of mutating module globals. This is a host-side prerequisite, not proof of dynamic allocation ownership.

The guest linker accepts a different code address and the assembly accepts both halves of the mailbox address. The offline `build_guest.py` utility validates a proposed arena and executable segment, without connecting to PCSX2.

Proposed arena: 0x8000 bytes, 64-byte aligned. Code occupies the first 0x1000-byte reserved range, mailbox begins at +0x1000, worker stack occupies +0x3000..+0x7000. The reported 4096-byte allocation is not enough for the existing worker stack alone. Do not use an observed address as evidence that this larger arena exists.

Offline verification in this session (clang/LLD 17):
- Legacy 880-byte load segment SHA-256 `2959b1e56f1e78abf4b15dc76c3dd84d9e300b39491b14f5736041907f58a127` matches the earlier experimental report.
- Example relocation at 0x01d205c0 produced a 912-byte segment, SHA-256 `36cd034780bdc9b7077b744b1c00ab406bf34bf5ac23f388f3759e79f5e84e34`.
- Second example at 0x01801000 produced a 912-byte segment, SHA-256 `ceddd60efd1c99e0b3f81fe85aee94d2ef5b0f65f0905fb62aa0d0ac23dc7048`.
- Assembly was locally transcribed with comments removed; the legacy byte hash verifies equivalent instructions. No ELF was run in an emulator.
- `python -m unittest -v tests.test_gt3_mailbox_host tests.test_gt3_guest_build`: 15 passed. Local Python source and test blobs matched the committed GitHub blob SHA values.

The original ISO archives and Linux dependency bundle were present in the workspace, but no runnable PCSX2 binary, BIOS or prior dynamic proof assembly/script archive was available. Container network access could not clone GitHub. No new live memory writes, instruction replacement, worker start/stop, or gameplay were attempted.

Remaining decisive gate: verify a reversible RPC routing boundary in an unmodified live guest. The offline builder does not solve this. Retain the actual prior bootstrap proof before further live experiments. The existing worker never exits, so no dynamic allocation containing it may be freed until a separate, tested shutdown protocol exists.


## Stock PCSX2 read-only observation tool

`research/gt3/observe_stock.py` is a research-only, **read-only** probe for
PBPX-95503 / 8AA991B0 / 1.10. It checks the running VM PINE identity and 14
original executable instruction words before sampling the native EE session
state, driver pointer, sequence, node count and node mask. It rejects mismatched
revisions and bad anchors. Strict programmatic calls reject changed watched
fields; the CLI diagnostic mode records those before/after changes in
`unstable_fields` and retains `installation_allowed: false`, so changing race
sequences do not prematurely stop a read-only observation.

From the repository root, with a stock GT3 session already running and local
Unix PINE socket(s) enabled:

```sh
python -m research.gt3.observe_stock --samples 20 --interval 0.5 /path/to/pcsx2.sock
python -m research.gt3.observe_stock --samples 20 --interval 0.5 /path/a.sock /path/b.sock
```

A sample is JSON with `lifecycle: "unclassified"` and
`installation_allowed: false`. This is intentional: the state words have
not been qualified against repeated real menu entry/exit, racing or disconnect.
Matching double reads also are **not** coherent snapshots: PCSX2 can advance
between reads, and there is no native compare-and-swap in PINE. This tool never
calls a PINE write method, attaches an adapter, modifies an ISO or attempts an
installation. All addresses are US 1.10 research anchors, not universal GT3
signatures. Existing modified-core guests will fail the original-code anchors.

Offline tests `python -m unittest -v tests.test_gt3_observe_stock`: 9/9 passed
locally on Python 3.13 using simulated endpoints. No stock PCSX2 session was
run for this addition. GitHub Actions on the research branch now defines jobs
for the full Python suite (3.10/3.13) and two repeatable offline relocations;
a successful workflow cannot qualify live ownership, native RPC routing or
guest-worker cleanup.


## Recovery inventory for the resumed research workspace

- Local toolchain: Python 3.13.5, clang 17.0.0 and LLD 17.0.0 on Linux x86-64.
- User-supplied GT3 USA v1.10 7z volume parts 001..007 were present. A
  libarchive header read identified a single ISO entry of **3,878,649,856**
  bytes. **Full archive extraction, ISO digest and boot verification were not
  completed**; the incomplete temporary extraction was removed. This is
  archive identification, not a verified playable image.
- `PCSX2LinuxDepend.zip` contains Linux dependency packages, not a
  verified executable PCSX2 build. No runnable PCSX2 or BIOS was available
  in the active workspace, so no VM profile, PINE socket or live game session
  was created.
- The prior dynamic allocator's exact bootstrap assembly, proof script and
  full raw logs were not recovered from the tracked GT3 research branch.
  The previous observations in this file remain historical reported evidence.
- The standalone modified-core PoC therefore was **not** reproduced during
  this continuation. No proprietary binary or extracted ISO is committed.
- The research CI workflow runs the full Python suite on 3.10 and 3.13,
  plus offline two-address guest builds on Ubuntu. See the branch's Actions
  history for the **current commit's** result; CI never bootstraps a VM.

These are explicit environmental blockers, not completed dynamic installation
qualification. Do not advance to a live write or worker start on the strength
of an archive listing or host-side test pass.
