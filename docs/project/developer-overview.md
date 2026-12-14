# Developer overview

PiNE.LINK is a host-side PINE client for linking independent emulator instances.
It installs temporary guest-memory hooks and transports packets; it does not
emulate the network hardware inside PCSX2x6 or modify game discs.

## Entry points

- `Start.cmd` runs `research.native_attach`, the default native-link watcher.
- `START_NATIVE.cmd` is a compatibility alias.
- `START_RELAY.cmd` / `pine_link.py` retain the legacy hub for coverage and comparison.

Start PiNE.LINK before cold-booting the cabinets. Each cabinet needs its own
settings, persistent data and PINE endpoint. See [cabinet setup](../link-setup.md).
The old `beta-tests/` folder and per-game root test launchers have been retired.
The Cobra and TC4 Python research launchers remain available with explicit paths.

## Code map

| Area | Location |
| --- | --- |
| Native startup, detection and attachment | `research/native_attach.py` |
| Shared LIBNET guest shim and game tables | `research/libnet/` |
| Shared i.LINK socket shim | `research/rrv/ilsock_shim.S` |
| GT3 frame exchange shim | `research/gt3/gt3_shim.S` |
| PINE transport | `pine_sol.py` |
| Legacy discovery and relay engines | `hub/`, `engines/`, `protocols/` |
| Optional legacy reader and printer | `adapters/`, `reader/` |
| Regression tests | `tests/` and `research/**/test_*.py` |

`research/` contains production runtime dependencies as well as experiments.
It must be included in source distributions. Per-game fingerprints and address
checks are still required; sharing a shim does not imply support for every game
using that library. Tekken native host integration remains in progress.

PCSX2x6 v0.3.0+ supplies Cobra card reading and printing. PiNE.READER is disabled
by default; the legacy implementation remains opt-in for older emulator builds.

## Review and validation

The [root README](../../README.md) lists current game coverage and test commands.
[Compatibility data](../compatibility.csv) and per-game guides distinguish
implemented paths from live qualification. Tests that build or emulate guest
assembly may need a MIPS toolchain or Unicorn; socket tests need local sockets.
Offline tests do not establish Windows gameplay qualification.

Review hook validation, mailbox ownership, timeout handling and restoration
before extending a game table. PINE does not provide atomic compare-and-write.
Emulator speed differences and pacing remain relevant to linked gameplay.

No emulator, BIOS or game image is distributed here. See
[licensing](licensing.md) for third-party distribution requirements.
