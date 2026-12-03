# GT3 USA v1.10: reproducible whole-heap fingerprint across cold boots (2026-12-01)

## Experiment
Two independent boot runs, complete original USA v1.10 ISO (3,878,649,856 bytes), unmodified stock PCSX2 2.9.129, isolated profile, PINE Read32 only. The snapshot scanner walked every 16-byte `pdistd::Allocator::Rep` header in address order from the global allocator object `0x004A9EC0` to `0x01F00000`. It checked previous/next pointers and reread the allocator object before returning. Each block is serialized as `[header address, next header address, prevFree, nextFree]`, then compact JSON and SHA-256.

### Results
- Cold boot A, 17.13s, 20.14s, 23.01s: **59 total blocks, 37 allocated, 22 free**, no observed chain errors; fingerprint `9a2283a93b5a51eeef6ca10d2f23a0676a50e6e8aa591b8ee82f3ab555684cc1`.
- Cold boot B, after startup convergence, three further independent samples at 2s intervals: **59 total blocks, 37 allocated, 22 free**, no observed chain errors, with the **same full 256-bit fingerprint**.
- Earlier startup snapshots differed in both runs, as expected; the convergence occurs during ordinary initialization, not immediately after loading CORE.
- The first run's captured poll times are relative wall-clock and not guest execution timestamps. The second-run sampler was reattached after the original test process timed out; its three confirmations are valid but **not** claimed to have specific wall-clock times since emulator launch.

This is reproducibility of an **unmodified game allocation layout**, not proof that an injected block would remain owned or executable. Repeat with navigated Arcade/i.LINK states and a separately allocated block before making those claims.

### Tooling
`research/gt3/heap_fingerprint.py` calculates and compares address-chain signatures, reporting added, removed and changed block headers. `tests/test_gt3_heap_fingerprint.py` exercises exact equality, unchanged-count metadata modifications, added headers and missing input. New tests were committed for normal repo CI, not claimed executed from GitHub in this report.

### Blocking next test
Get a clearly owned **global** allocation in a controlled experimental build, retain the returned pointer across Arcade entry/exit and race transitions, then observe whether its allocation header remains marked and tracked by GT3. Do not borrow one of the 37 game allocations; GT3's temporary Arcade subheap is explicitly freed after use. A stable header does not establish EE dynarec coherence.
