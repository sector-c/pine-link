# GT3 USA v1.10: Arcade i.LINK dispatch and race-start callgraph

Research date: 2026-12-01. **Static original-game code verification succeeded.** The hook is **not** enabled for normal PiNE.LINK, and no non-paused installer or stock-PCSX2 live transition trace has been demonstrated by this investigation.

## Original-game evidence

## Earlier Arcade -> i.LINK dispatch: new primary candidate

Independent reference source: [T010 arcade controller](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/game/menu/arcade/T010_arcade_control.cpp), [T013 i.LINK connect page](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/game/menu/arcade/T013_arcade_ilink.cpp), [T138 RaceLinkBattle](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/game/race/modes/T138_race_link_battle.cpp). Function semantics are from the public reference decompilation; **the instruction words and direct JAL cross-references are verified independently from original 1.10 CORE.GT3**.

| USA v1.10 address | Instruction | Role |
| --- | --- | --- |
| `0x001151C0` | `27BDFFC0` | `ArcadeControl::mainLoop` starts; executes top-page selection |
| **`0x001152CC`** | **`0C0453F0`** | **Single direct `JAL 0x00114FC0` to `ArcadeControl::runILink`, from the i.LINK mode dispatch** |
| `0x001152D0` | `0200202D` | Original MIPS delay-slot instruction, `move a0,s0`, must be preserved |
| `0x00114FC0` | `27BDFF90` | `runILink(again)` entry; starts CONNECT state if `again==0` |
| `0x00115090` | `0C0455F4` | `runILink` calls `runConnectPage` |
| `0x001157D0` | `27BDFDB0` | `ArcadeControl::runConnectPage`: performs key exchange, status reads, topology updates |
| `0x00115880` | `0C08B4EE` | Connect page gets native link object |
| `0x00115888` | `0C08B4D8` | Connect page resets selected native link state |
| `0x001158FC` | `0C09BB8E` | Connect page asks original driver for status |
| `0x001150A4` | `0C045698` | Post-connect wait/barrier page `0x00115A60` |
| `0x0011512C` | `0C045784` | Later selection/sync page `0x00115E10` |
| `0x00102D2C` | `0C08B4C8` | **Boot-time** native link object creation; proves some driver setup predates menu |

The startup also creates its SIF context and binds clients (`0x00102AA0`, `0x00102AC8`). Original SIF *binding* is not the same event as an original dependent PFIM message. The callpath shows the original game already prepares the driver before entering Arcade i.LINK. Our adapter would ideally replace only network-related work on first i.LINK menu selection, not globally prevent the game's normal boot.

**The first proposed bootstrap hook should be evaluated at `0x001152CC`, not `0x001856B8`.** The call lies after the player chooses i.LINK and before the connect page's original key exchange. It should be possible to preserve its original delay-slot arguments, invoke a guest-owned installer, then tail-continuate through the original `runILink` call. This is a *hypothesis* requiring execution-order, allocator-safety and recompiler-coherency testing.

The alternate `runILinkOnly` path at `0x00114AC0` calls `runConnectPage` via `0x00114AFC` and is **not captured** by the mainLoop hook, so tests must determine whether it can occur in a supported normal launch. A hook at the connect-page call(s) can cover both paths, but would require evaluating repeatability and preserved arguments carefully. On reconnect loops inside `runILink`, the dispatch hook does not re-execute, so an installed adapter would need to remain owned throughout those loops.

**Do not use `link_enabled` (`0x00352CD8`) as a first-lobby trigger.** It is set in `F_0022D870`, which the game calls only when starting the actual RaceLinkBattle session; early PFIM menu activity occurs before that flag is set.

Source: privately supplied *Gran Turismo 3: A-spec* USA v1.10 disc image; original CORE.GT3 SHA-256 `fdcea2aa43231873592adee0fb96499f2e40979e0269191af1eafcf95da12b0b`. The verifier decompresses the original EE load image at `0x00100000` and rejects all other original-core hashes and revisions. The verified EE image SHA-256 is `e7a00af1e924711e2441c9c0c00ad3a1f4b3f8b251cafac644a94d059abf3645`. No extracted game binary is committed.

| Original EE address | Original word | Observation |
| --- | --- | --- |
| `0x001853A0` | `27BDFF70` | `RaceLinkBattle::virtual_8`, the **late race-start** function, not the i.LINK menu entry; its address appears in function tables at `0x002B7CAC` and `0x0032A464` |
| `0x001856B8` | `0C08B61C` | Late race-start `JAL 0x0022D870`, **too late for pre-lobby PFIM installation** |
| `0x0022D904` | `0C08B30E` | Session initializer invokes link-enable helper `0x0022CC38` |
| `0x0022CC40` | `AF82B2E8` | Enable helper stores 1 to `-0x4D18(gp)` |
| `0x0022D914` | `0C09B10A` | Initializer calls original native `memalign` (`0x0026C428`) with alignment 16 and size `0x1000`, as the live instruction sequence supplies |
| `0x00185798` | `0C08B66A` | Game-level teardown invokes native session shutdown `0x0022D9A8` |
| `0x0022D9C0` | `0C08B312` | Shutdown invokes link-disable helper `0x0022CC48` |
| `0x0022CC4C` | `AF80B2E8` | Disable helper stores zero to `-0x4D18(gp)` |

The original startup instruction pair at `0x00100034` and `0x00100048` provides the initial `gp = 0x003579F0`. Hence `gp - 0x4D18 = 0x00352CD8`: the existing `link_stage.py` field named `link_enabled`. A full GP-relative load/store scan found exactly two writes and one read of that field in the original EE image, at `0x0022CC40`, `0x0022CC4C`, and `0x0022CC54`. This ties existing read-only PINE state observations to actual setter/clearer instructions.

Two separate earlier-location calls, `0x00102AA0 -> 0x0026E3E0` (original EE RPC initialization) and `0x00102AC8 -> 0x0026E530` (original SIF bind), confirm that EE driver setup has a separate call path from game-level session enablement. Their **runtime timing cannot be inferred from address order**. This analysis does not assume the SIF context is untouched until the i.LINK menu.

## Working hypothesis and boundaries

**Revised on-demand execution candidate: `0x001152CC`**, the original Arcade menu mode dispatch into `runILink`. `0x001856B8` remains a useful **late race-start marker only**. Neither has passed the no-pause installation proof.


## PCSX2 PINE Write32 / EE recompiler contract

Inspected upstream stock PCSX2 implementation (source inspected 2026-12-01):

- [PCSX2 PINE.cpp](https://github.com/PCSX2/pcsx2/blob/master/pcsx2/PINE.cpp): PINE `MsgWrite32` dispatches to `vtlb_ramWrite<mem32_t>(a, value)` in `PINEServer::ParseCommand`. This is serviced from the PINE server's separate `ClientLoop` thread.
- [PCSX2 vtlb.cpp](https://github.com/PCSX2/pcsx2/blob/master/pcsx2/vtlb.cpp): `vtlb_ramWrite` validates the mapped RAM pointer and then writes the bytes via `std::memcpy`. No `Cpu->Clear`, recompiler flush, guest ICache action, CPU-thread dispatch, atomic compare-exchange, or synchronization is visible in this direct path.
- An IPC `Write32` success and a subsequent PINE readback consequently demonstrate only a memory value, **not a valid guest-executed hook**. The exact checked-in 2.9.129 binary's behavior still requires direct qualification; source inspection alone does not prove every JIT or protection interaction.

This is an additional blocker to a *pure live-PINE patch of executable code*. The proposed operational split is:

1. At the **post-CORE-load bootstrap handoff `0x01000650`**, arrange a small trampoline through PCSX2's cold-boot patches on the *bootloader* (not at the CORE address that the loader later overwrites). Exclusive executable storage and complete ABI preservation remain unproven. A stock PCSX2 game-patch mechanism is a candidate but its timing, ownership, and policy must be verified; no such bootstrap has been implemented.
2. Wait until the **game's own `0x001152CC` i.LINK dispatch** runs. Save complete caller-visible state, preserve original `0x001152D0` delay-slot semantics, and allocate an exclusive guest-native 32 KiB adapter arena from a verified allocator-safe context.
3. Report an owned destination to PINE, let the host fill the **data** bytes, verify checksum, synchronize guest instruction and host recompiler cache, then install the 14 existing integration sites **from guest-controlled execution** only when all original RPC users are quiescent.
4. Report `READY` only after verifying relocated adapter, hooks, worker readiness, and host acknowledgement. Continue to original `runILink` with original registers and return address. Timeouts, stale process epochs, or JIT ambiguity must remain `FAILED`, never proceed on an unverified partial hook.

This is a testable architecture **not an established working installer**. A cold-boot hook does not magically guarantee dynamic 14-site guest patch/JIT coherence or stop other EE/IOP threads.

## GT3 bootloader: verified post-core-load handoff and patch-order caveat

Original privately supplied USA v1.10 `PBPX_955.03` ELF SHA-256: `00a9bec4b54ff2557c3f362de935d4416456f6a979bcd15db94ca500720c7d3b`. It loads at **`0x01000000`**; original `CORE.GT3` instead decompresses to **`0x00100000`**. The two are separate binaries, not alternative labels for one executable.

Original PBPX evidence, verified by independent MIPS disassembly and `research.gt3.bootstrap_handoff_audit`:

| Boot EE address | Instruction | Role |
| --- | --- | --- |
| `0x010005A4` | `0C401272` | Original `JAL ImageLoader::load` at `0x010049C8`; loader decompresses, verifies and copies CORE |
| `0x01000608` | `16200008` | `bnez s1` checks nonzero loaded-core entry and branches toward successful handoff |
| `0x01000648` | `0220202D` | `a0 = s1`: loaded core's entry address |
| `0x0100064C` | `0200302D` | `a2 = s0`: bootstrap argv |
| **`0x01000650`** | **`0C405BDC`** | **One direct `JAL 0x01016F70` (exec_ps2_with_sbus_cleanup), after CORE load and loader cleanup** |
| `0x01000654` | `24050002` | Original MIPS delay slot: `a1 = 2` |

Bootstrap semantics cross-checked against the [public GT3 bootstrap `main.cpp`](https://github.com/Silentwarior112/gt3-decomp/blob/main/bootstrap/src/main.cpp) and [bootstrap linker map](https://github.com/Silentwarior112/gt3-decomp/blob/main/bootstrap/link/bootstrap.ld). Because the bootloader **writes the decompressed CORE image after boot starts**, a PCSX2 `patch=0` that directly targets `0x001152CC` when the ELF boots is liable to be overwritten by `ImageLoader::load`. Applying it again every frame is not a demonstrated safe alternative and may collide with a hot EE recompiler.

**Revised first-hook candidate: `0x01000650`, not `0x001152CC` directly at PCSX2 boot.** It is the bootloader's call just before `ExecPS2`, after `CORE.GT3` has been loaded and verified. A bootstrap hooked there could prepare the later **game-controlled** i.LINK dispatch at `0x001152CC` before CORE first executes. It still needs proven guest-owned temporary executable space, MIPS ABI and delay-slot preservation (`a0=entry`, `a1=2`, `a2=argv`), return/ExecPS2 continuity and PCSX2 cache behavior; do not install it on a normal game yet.

The [PCSX2 Patch.h](https://github.com/PCSX2/pcsx2/blob/master/pcsx2/Patch.h) documents `patch=0` as on-boot only; [VMManager.cpp](https://github.com/PCSX2/pcsx2/blob/master/pcsx2/VMManager.cpp) calls `Patch::ApplyBootPatches()`, then `mmap_ResetBlockTracking()` and `ClearCPUExecutionCaches()`. The research-only `research.gt3.boot_patch_admission` writes an **identical-word** no-op `PBPX-95503_8AA991B0.pnach` line for `0x01000650` and **never** installs it. This tests PCSX2 per-game patch discovery; it does *not* implement a bootstrap or validate guest execution. It also rejects a boot ELF whose SHA-256 is not exactly the known original, and refuses to overwrite existing pnach files.

Reproduce against privately supplied originals:

```sh
python -m research.gt3.bootstrap_handoff_audit /private/original/PBPX_955.03
python -m research.gt3.boot_patch_admission /private/original/PBPX_955.03
GT3_ORIGINAL_BOOT=/private/original/PBPX_955.03 python -m unittest tests.test_gt3_bootstrap_handoff_audit tests.test_gt3_boot_patch_admission
```

**Unproven:** bootstrap control transfer, executable space lifetime past `ExecPS2`, native guest allocator access at the late i.LINK transition, JIT coherency for guest-installed hooks, and any no-pause game race. The current PR remains read-only research.

## Next controlled measurements

1. On fresh stock PCSX2, observe `0x001152CC`, `0x00114FC0`, `0x00115090`, and `0x001157D0` during non-link Arcade, first connect, cancel, timeout, disconnect, race, and reentry. Log call counts, VM state, thread, PC/RA/SP, process epoch and original link/PFIM counters.
2. Verify that the first dependent PFIM/other hooked request is strictly later than the chosen boundary; check whether alternate `runILinkOnly` can occur through normal UI. Run on both EE recompiler and interpreter.
3. Confirm an **exclusive guest-owned** first-stage storage and a deterministic, verifiable native allocator/JIT coherency contract. Preserve JAL delay slot `0x001152D0` and branch return semantics. A PINE RAM readback alone is not proof.
4. Only then test guest-controlled `INSTALLING -> READY / FAILED` and continuation to the *original* `runILink`; leave the existing adapter and 14-site integration unchanged.

## Reproduce static analysis

From repository root, on private original CORE.GT3:

```sh
python -m research.gt3.transition_entry_audit /private/original/CORE.GT3
python -m unittest tests.test_gt3_transition_entry_audit
GT3_ORIGINAL_CORE=/private/original/CORE.GT3 python -m unittest tests.test_gt3_transition_entry_audit
```

The optional original-data test is skipped unless `GT3_ORIGINAL_CORE` is set. A complete original-data run passed five tests locally; the data-free suite passed four with one expected skip. Neither command connects to PINE, patches a game, or authorizes a live installation.

**Safety state: `safe_to_patch_running_ee=false`, `safe_to_install_adapter=false`.**
