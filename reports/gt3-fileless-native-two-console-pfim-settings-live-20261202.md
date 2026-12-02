# GT3 fileless dynamic-native two-console i.LINK settings and PFIM (2026-12-02)

**Verified:** A fresh, owned two-console stock PCSX2 2.9.129 run of original GT3 USA v1.10, with **zero user .pnach files, no ISO copies or edits, no patched PCSX2 binary, and no manual pause**, successfully executed the complete RAM-only late bootstrap and native discovery. Both consoles visibly reached original **i.LINK Battle Settings** with complementary Console IDs **2 and 1** and **Compete** options.

This is research-only. **PFIS and race/results are NOT qualified by this run**. The earlier 5,053 PFIS milestone used the different cold-boot patch route.

## Verified trace and images

1. Both emulator processes were launched from disposable, isolated PCSX2 profile *copies*, with original ISO path reused without duplication, cheats and compatibility patches disabled. Each PINE Unix socket was owner-matched to its exact emulator process.
2. Original GT3 heap and driver admission: global heap base `0x004B2C10`, start boundary `0x004B2C0C`, original i.LINK dispatch and zero original CORE padding. No user pnach files were supplied.
3. A fileless four-span original CORE gate was delivered only through PINE and the guest's normal first i.LINK selection called original `memalign(64,32768)`. Both returned `0x01D205C0` as their own native allocation (independent guest address spaces), with allocator-owned block headers.
4. Both per-guest, dynamically linked **2,468-byte** native EE worker/13-site guest installer images were uploaded and read back at their respective native pointers. Exact payload SHA-256: `66838b5a0686d70bb29f9f27e0e7e44dfed0d5d87cc425f4aa0007287551dc53`. Host attached before CORE ready pointer arming, with zero preinstalled peers.
5. Second original i.LINK selection executed guest-owned installation of all **13 original instruction sites**. Both guest statuses reached `2`, both workers ready, the first four native PFIM requests completed with no observed host fault.
6. A visually verified **third original i.LINK selection** on each guest entered the game's actual i.LINK Battle Settings UI. At the final event `t=144.668s`, original native **RPC requests/completions: 2,226/2,226**, all **PFIM** (1,155 for peer 0 and 1,071 for peer 1), callbacks published **2,232**, topology generation **2**, guest installation statuses **[2,2]**, both native workers still ready, no reported host faults, **zero PFIS requests or errors**.
7. The original settings GUI screenshots explicitly show Console ID **2** on peer 0 and Console ID **1** on peer 1, both with **Compete**. The owned PCSX2 processes were disposed and reaped; exit codes **[-9,-9]** after forced SIGKILL, **not** graceful emulator exit. No active guest was hot-freed or reattached.

## Exact source provenance and avoid confusing gate variants

The successful 2,226-PFIM run used the **guest-stack-preserving a1 version** of the four-span gate, rather than the earlier separately working GP-reload ABI tail:

- Live MIPS assembly SHA-256 `05f8405d27b394412f5b5723ccc08d59868e09d6aff04688a7fd76869f9a118a`, exact Git blob `48c855e592d671edfb1ad9c01197baad9e6a5e5c`, archived at [stack ABI MIPS source](evidence/gt3-no-pause-recovery/fileless_late_gate_v3_stackabi.S.txt).
- Live Python gate source Git blob `2ffcd665495258d7fca83e9a3f5a4cdd9ebdce83`, archived at [stack ABI gate compiler](evidence/gt3-no-pause-recovery/fileless_late_gate_v3_stackabi.py.txt).
- The independently live-tested first 4-PFIM version instead replays original GP-relative `lw a1,-0x6a2c(gp)` before stock `runILink`, with MIPS Git blob `da52419072ba6b6c9b6eec2bf9b10bd3314b1fc6`. The active research gate is currently pinned to that independently verified build, and 62 focused regression checks passed after adding source checksum and teardown process-liveness guards. The different gate source hashes are intentional; do not quietly treat them as identical.

The exact **successful run** trace SHA-256 is `604a1eb47787dfe2e785c8796a9d0ae9c55e88211fb8af6ee14f1e682463380f`. Full reproducibility bundle `gt3-pr81-fileless-network-discovery-20261202.zip`, SHA-256 `69216b6351a11d2df23da28411105062bf7fe5d9dda293c327cfd28cd7ef1a2f`, contains the runner, trace, final GUI screenshots, both source variants used at runtime, dynamic adapter/host code and hash manifest, but excludes ISO, BIOS and emulator binaries. Bundle is a conversation artifact, **not** a GitHub binary.

## Remaining gates for PiNE.LINK main

- Advance settings **Compete** into original two-console race and verify bilateral PFIS traffic using the fileless dynamic allocation path. Avoid comparing or adding counters from unrelated prior boot-patch PFIS sessions.
- Qualify controller synchronization, first race abandonment, repeated same-session race, two-lap finish/results, process-exit lifecycle and save-state/reset behavior separately. The two CORE padding spans and added ready/ABI caves are original zero-filled code gaps, **not formally allocator-owned memory**. Case-specific EE recompiler execution does not prove universal hot-patch safety.
- Replace the hardcoded disposable Linux/Xvfb evidence runner with an explicitly opt-in owned-startup implementation before any main or Windows user flow. Preserve normal working GT3 pause-gated relay and the original media.

The successful traces/verification support a genuine fileless **native discovery and Compete UI** proof, not completed multiplayer race or production readiness.
