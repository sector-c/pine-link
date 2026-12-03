# GT3 fileless dynamically allocated adapter: full two-console PFIS race transport (2026-12-02)

**Milestone passed: actual stock PCSX2 two-console original GT3 USA v1.10 i.LINK Battle -> Compete -> Super Speedway -> bilateral original PFIS, using zero user .pnach files, an untouched original ISO, no emulator pause and a GT3-owned native allocation for each dynamic EE adapter.**

**Not passed:** first lap completion, two-lap results transition, both independently controllable racing HUDs, same-session repeat race, non-Linux startup, graceful process shutdown, save-state/reset, or general production safety. Research PR #81 remains draft; main continues to use the working pause-gated native relay.

## Actual live run

Two private, disposable stock PCSX2 2.9.129 Linux/Xvfb instances, original complete GT3 USA v1.10 ISO and BIOS (never copied/repacked/patched), user patches and cheats disabled, PINE Unix sockets matched to each owned emulator PID, no pause commands. The runner made a disposable PCSX2 *configuration profile copy*, **not** a game/ISO copy. This is a no-pnach/fileless guest bootstrap, **not** a claim that testing created zero files of any kind.

1. Each original game reached an idle native driver and initialized GT3 global heap. The host applied a verified four-span bootstrap in original CORE after-return padding through PINE only.
2. Each first original i.LINK selection called the actual GT3 native `memalign(64,32768)`, returning independent 32 KiB owned allocations at `0x01D205C0` in each guest's memory. Genuine native allocator Rep headers confirmed ownership, and a guest-native code image was prepared at each runtime base.
3. Both independent 2,468-byte dynamically linked full EE guest packages were uploaded and read back; package SHA-256 `66838b5a0686d70bb29f9f27e0e7e44dfed0d5d87cc425f4aa0007287551dc53`. A two-guest host cohort attached before readiness was armed, and the original 13 sites remained unmodified until guest entry.
4. Second original i.LINK selection invoked guest-owned 13-site hook installation, preserved original already-executed SIF binding, verified full hook replacement + original cache requests. Both guest status words `2`, both native workers ready; first PFIM RPCs 4/4 completed.
5. Third i.LINK selection reached visible complementary **i.LINK Battle Settings**, Console ID 2 vs ID 1, and Compete. On-screen input advanced to original Super Speedway track/Class C/Altezza RS200/Racing setup. Both original instances loaded the same track; one showed a genuine **Lap 1/2 race HUD**, the other showed cinematic/broadcast presentation. Do not claim two independently controlled vehicles.
6. Live run was stopped explicitly at `t=301.800s` after sustained PFIS. Both guest installer statuses stayed **[2,2]**, worker readiness **[true,true]**, host faults **0**. Counters: **5,717/5,717 total native RPC requests/completions**; **2,527 PFIM** (peer 0: 1,007; peer 1: 1,520); **3,190/3,190 original PFIS** frames sent and completed (**1,595 per peer**); zero PFIS failure/future/cancelled replies; **2,529 callbacks**, topology generation **2**.
7. After stopping the host, both exactly owned emulator PIDs were terminated and reaped before PINE host closure; exit codes **[-9,-9]**, requiring force rather than graceful shutdown. No hot free of hooked guest executable memory and no surviving owned research guests.

The screenshot of Super Speedway establishes real race presentation and a visible lap 1/2 HUD; the positive PFIS frame/completion counters independently establish real original bilateral race protocol traffic. Neither alone proves remote vehicle rendering, full race finish or results.

## Exact executed source, independently preserved

This run used the **native-stack-preserving ABI** version of the four-span gate. The original GT3 caller supplies `a1` to `runILink`, but `memalign` overwrites it. The guest gate saves/restores original `a1` on stack, then continues into stock `runILink` with original RA and `a0`. That fixes the previous wrong menu dispatch.

- Original live MIPS source: `research/gt3/guest/fileless_late_gate_stack_abi.S` (and archived exact text snapshot), SHA-256 `05f8405d27b394412f5b5723ccc08d59868e09d6aff04688a7fd76869f9a118a`; fixed spans: `0x00285824` (28 B), `0x0028E760` (32 B), `0x00308080` (24 B), `0x00308100` (40 B).
- `research/gt3/fileless_late_gate_stack_abi.py` rebuilds that source with an exact SHA-256 admission guard and process-local cache, compiling a private source snapshot rather than a mutable working file. Four compiled gate section digests are hardcoded in `tests/test_gt3_fileless_late_gate_stack_abi.py`.
- `research/gt3/fileless_dynamic_guest.py` builds native adapter+guest transaction independently for the actual GT3-returned base. `research/gt3/fileless_dynamic_cohort.py` now imports the compiled, pinned stack-ABI gate, requires owned disposable PCSX2 processes, stages both payloads, attaches relay before arming gates, checks per-guest hook inventories, and forbids retiring PINE host until **actual** `process.poll()` confirms all owned hooked guests have exited.
- The alternative GP-reload ABI v3 gate remains separately available and had previously passed the first no-pause two-console 4/4-PFIM live milestone. Do not mix their binary SHA values.

Offline validation: **68 focused tests passed** against the original decoded GT3 CORE including the native stack-ABI gate binary, source mutation refusal, dynamic linked guest installer instruction interpreter at three native pointers, original CORE ownership preflight, host fault injection, PINE/VM disposal liveness and visual menu selection. This is not an all-repository green CI claim.

## Evidence bundle and provenance

`gt3-pr81-fileless-dynamic-pfis-race-20261202.zip`, SHA-256 `759eff572ee9d7715b5dffd39317b206d6b12dab8e239805625e3d953bfab9f0` (2,857,613 bytes). Includes original event trace SHA-256 `29e97f4eff5cbc4dd288ca03157ffd4549190e885d057b87054b4786752d0a76`, exact runner SHA-256 `903b32337f25d721bebbaa182768e537a716a0b829fa61f2d46e848c65fcedf9`, actual settings and race screenshots, live compiler/ASM and dynamic host/guest source snapshots, emulator logs and per-file hash manifest. **No ISO, game code extraction, BIOS or PCSX2 binaries included.** The evidence bundle is stored as a verified downloadable conversation artifact, not as a giant binary in GitHub.

## Remaining PR completion gates

The fileless late native allocator, dynamically relocated guest 13-site installer, native PFIM/PFIS/PFWE relay, and initial original two-console race traffic are now live-proven together. The remaining work is durable integration and hardening: an owner-managed, user-configurable and explicitly opt-in launcher (not hardcoded isolated Xvfb profiles), independent lifetime validation of the original CORE after-return spans under save states/resets, race abandonment -> same cohort -> another race, full results screen, both controllable peers, and Windows equivalence. The tests' forced SIGKILL teardown needs replacement with a clean and safely verified user-facing shutdown lifecycle. **Do not merge to main or replace the working pause-gated route as default merely because PFIS passed.**
