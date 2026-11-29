# Cobra original-asset live qualification: CBRLOAD-free dongles and Pair Play

**Date:** 2026-11-28 Arizona / 2026-11-29 UTC. **Status:** PARTIAL, **NOT A RELEASE ACCEPTANCE**. Related [PR #22](https://github.com/sector-c/pine-link/pull/22) and [Pair Play qualification issue #23](https://github.com/sector-c/pine-link/issues/23).

## Proven with original user-supplied assets

- The **exact PR #22 `cobra_dongle.py` blob** (`658231184e96047d6cf13b7fb14d0fd21fa2400f`) read both original PS2-format Cobra dongles **in memory**, without writing, executing or separately requesting CBRLOAD.
- Verified built-in original executable SHA-256: **JP CBR1** `1ff83980f604e51e3ededc036f7006bc17c60a3a6c2da18b5cc438e75af04e39`; **EX CBR2** `61876aaebfd02ad8793ac9b887ee01432d91e8f47c896d5e50e8678fa8f34e89`. Both yielded the expected 256-entry native SRAM table with SHA-256 `2c055c798d9cfe7ad23c03b6fca0ae338c623f0708325a79052ce8cf94eb1abc`.
- Original SRAM was 32,768 bytes, inspected checksum-valid for both native records. PCB2 preparation changed only selector/checksum bytes and maintained independent writable data. The original game CHD, boot ELF, SRAM and dongles retained their original SHA-256 hashes.
- On **stock PCSX2x6 v0.2.22 Linux AppImage** with two separate local profiles, EX and JP each passed original code fingerprint, complementary PCB1/PCB2 role, cold readiness and a bounded native mode-3 relay. The same private profiles were gracefully stopped and restarted; **both revisions passed a fresh cold readiness and relay again** (EX initial 35 s, restart 20 s; JP initial 20 s, restart 15 s). Both private EX/JP SRAM files remained the correct native role with valid checksums.
- Using ordinary local gun/pedal/coin inputs, the **EX** game showed native cooperative confirmation on both screens, selected Normal, passed the tutorial, and reached both `STORY 1 / Shadow of Casino Tower / AREA 1` title screens during a clean 95-second bounded relay. This is meaningful original-game Pair Play evidence **but not complete synchronized combat**.

## Outstanding gameplay failure and test-environment limitation

- **150-second EX trial:** both cabinets selected cooperative play, Normal and tutorial; Lady reached visible Stage 1 gameplay while Cobra stayed on black. The relay finished 150 seconds without PINE transport error but transport states stayed asymmetric: PCB1 largely `(mode3,state0x200)` and PCB2 advanced to `(mode3,state0x700)` at approximately 80 seconds. The private emulators were stopped gracefully and SRAM remained valid. Trace recorded 15,767 publish and 15,739 receipt events, **not** proof of native consumption.
- **Staggered-input EX trial:** both again selected cooperative play and tutorial. Cobra reached visible Stage 1 while Lady remained black. About 139.6 seconds into the attempted 175-second relay, one emulator received **SIGKILL (-9)**, PINE disconnected and the relay failed. Linux cgroup: `memory.max=4,294,967,296` (4 GiB), `memory.peak=4,294,971,392`, `memory.events: oom=1, oom_kill=1`. The surviving emulator saved cleanly. This run was **resource-constrained and cannot establish a source-level relay defect**. The prior both-alive asymmetry requires an adequately provisioned repetition too.
- No native Windows PCSX2x6 execution or **actual Windows `cabinet_prepare.py` + `cabinet_launch.py`** gameplay has been performed. The live Linux run used the preexisting explicit `research.cobra_continuous_session` relay. Full Stage 1, independent scoring and second complete cooperative game after restart remain unqualified.

## Release decision

**PR #22 must remain draft and unmerged under the maintainer's acceptance gate.** Real EX/JP dongles and native SRAM are proven CBRLOAD-free. Full cooperative gameplay on both active player views, continued scoring, repeat gameplay after both emulators restart and native Windows Cabinet Manager qualification still need reproducible evidence. The root cause of the asymmetric handoff is unknown; memory pressure is a confirmed confounder. Do not force guest selection, alter original firmware, or equate relay publications with native packet consumption.

The private user evidence bundle consists only of textual summary metrics and selected screenshots; original game images, BIOS, dongles, SRAM and full packet payload traces are not committed.
