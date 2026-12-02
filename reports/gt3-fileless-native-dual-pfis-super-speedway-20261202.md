# GT3 fileless native-allocator: two-console Super Speedway race + original PFIS (2026-12-02)

**LIVE MILESTONE PASSED:** Two owned stock PCSX2 2.9.129 guests, original GT3 USA v1.10, original unmodified ISO, *zero* external game .pnach files, **no EE pause**, native GT3 allocator-supplied 32 KiB RAM for each adapter, both 13-site guest installers verified in status 2, two native workers ready, correct complementary i.LINK Settings/Compete negotiation, and **authentic on-track Super Speedway with live original PFIS frame requests/completions**. Lead console displayed original position **1st / Lap 1/2** HUD and accelerated to **18 mph** under a separately logged held-throttle input.

**Not demonstrated:** completed lap, lap 2, results screen, car collision, second independent controllable HUD, repeated race after completion, generalized EE cache safety, clean/graceful emulator exit, or production-grade launcher. **Main is unchanged; PR #81 stays research-only draft.**

## Original clean startup and fileless late installation

The research owner runner `run_fileless_dual_live_v3_race.py` launched two fresh disposable original stock PCSX2 guests with individually owned PINE Unix sockets and separate Xvfb displays. Their profiles explicitly disabled patches/cheats and had **zero** user .pnach files. The host did not copy, rewrite, patch or build a second game ISO. It read original GT3 native heap/driver signatures, installed the four-span v3 ABI-preserving late allocator CORE gate **in live RAM via PINE**, and visually verified I.LINK Battle was highlighted on both guests before delivering any Cross input.

Both original games executed their own `memalign(64,32768)` and returned native-owned allocations at `0x01D205C0` in their **separate** guest address spaces. PINE uploaded dynamically relocated 2,468-byte native EE adapter/guest installer packages, read them back, attached the original two-console host with **0 preinstalled peers**, then armed the installers. On the second visually verified I.LINK selection, both guest statuses became 2, both workers became ready, and 4/4 original PFIM requests completed. On the third selection the real I.LINK Battle Settings appeared (Console ID **2** and **1**), and each console accepted **Compete**.

## Original game race sequence and input

- Guest 0 (Console ID 2) displayed its genuine **Waiting...** screen. Guest 1 (Console ID 1) passed the synchronized countdown and original **Super Speedway** track selector.
- The operator/test controller selected **Super Speedway**, **Class C**, **Altezza RS200**, **Automatic**, then **Racing** on Console ID 1. The other console waited throughout track/car setup.
- Original race rendering appeared on both consoles: Console ID 1 reached the **1st position / Lap 1/2** racing HUD and speedometer; Console ID 2 rendered Super Speedway from its presentation/broadcast-style camera. The second console's independently controllable HUD was **not** verified.
- A bounded **9.004-second** simulated Cross/`K` throttle hold was sent to both owned emulator displays and explicitly released. The lead console's later `live-018-1.png` screen showed an actual **18 mph** speedometer reading at approximately 14.5 seconds of first-lap race clock. This demonstrates input response and nonzero speed, not two-car steering or a completed lap. There is no observed wall collision.

## Final original PINE host counters (t=301.800 s)

| Metric | Guest 0 | Guest 1 | Total |
|---|---:|---:|---:|
| Original PFIM requests / completions | 1,007 / 1,007 | 1,520 / 1,520 | **2,527 / 2,527** |
| Original PFIS requests / completions | **1,595 / 1,595** | **1,595 / 1,595** | **3,190 / 3,190** |
| PFIS frames submitted | 1,595 | 1,595 | **3,190** |
| PFIS failure / future / cancelled replies | 0 / 0 / 0 | 0 / 0 / 0 | **0** |

The host recorded **5,717/5,717 total original RPC completions**, both installer statuses `[2,2]`, both workers ready, topology generation 2 and no `host_fault` event. The runner reported 2,529 callback publications. This is **PFIS from the fileless dynamically allocated guest path**, not the separately verified boot-.pnach route.

The experiment stopped by an explicit test-harness stop request after capturing its targets. Both exact owned processes were terminated and reaped with exit codes `[-9,-9]` after the shutdown grace period, meaning **SIGKILL was necessary**. No claim of graceful exit or hot detachment from a live hooked emulator.

## Evidence and reproducibility

Downloadable evidence artifact: `gt3-pr81-fileless-two-console-pfis-real-race-20261202.zip`, 5,532,345 bytes, SHA-256 `461208222882cb4c6f8e9315c45526385fa02d23ed3763a503efeca0eafea5e3`. It includes the **complete unabridged trace**, a separate 9.004-second throttle-input log, the exact disposable owner runner, source snapshots of the gate, dynamic guest, host cohort, menu guard and transaction, before/after two-console screenshots including the **18 mph** HUD, emulator stdout, and a per-file checksum manifest. The source code and runtime evidence are not assertions of production safety. It excludes the original BIOS, ISO, emulator binaries, user saves and private profiles.

Original trace SHA-256: `29e97f4eff5cbc4dd288ca03157ffd4549190e885d057b87054b4786752d0a76`. Original runner SHA-256: `903b32337f25d721bebbaa182768e537a716a0b829fa61f2d46e848c65fcedf9`. Lead 18 mph screenshot SHA-256: `dab8241b54047a39b3a3939a9dc4dcbfc8f2d54d59885f28621f5d0bfdd293ee`.

**Scope of this milestone:** original GT3's native fileless i.LINK multiplayer transport entered a real race and completed thousands of original synchronized PFIS frames. This resolves the **first fileless PFIS on-track blocker** previously outstanding in [the earlier settings-only report](gt3-fileless-dual-third-ilink-settings-pfim-20261202.md). It does not resolve production hardening, memory-cave ownership/JIT race safety, restartless repeat racing, two independent drivable HUDs, lap/results lifecycle, or graceful shutdown.

**Next integration gates:** (1) keep the fileless path explicitly research/opt-in, (2) replace temporary hardcoded owner-runner with a portable launcher that never duplicates user media and safely tears down on failure, (3) qualify same-cohort abort/reentry and true results transition, (4) independently qualify CORE padding/JIT coherence and save-state/reset fault handling before enabling by default.
