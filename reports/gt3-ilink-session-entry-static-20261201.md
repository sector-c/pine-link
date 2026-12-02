# GT3 USA v1.10: game-level i.LINK session entry candidate

Research date: 2026-12-01. **Static original-game code verification succeeded.** The hook is **not** enabled for normal PiNE.LINK, and no non-paused installer or stock-PCSX2 live transition trace has been demonstrated by this investigation.

## Original-game evidence

Source: privately supplied *Gran Turismo 3: A-spec* USA v1.10 disc image; original CORE.GT3 SHA-256 `fdcea2aa43231873592adee0fb96499f2e40979e0269191af1eafcf95da12b0b`. The verifier decompresses the original EE load image at `0x00100000` and rejects all other original-core hashes and revisions. The verified EE image SHA-256 is `e7a00af1e924711e2441c9c0c00ad3a1f4b3f8b251cafac644a94d059abf3645`. No extracted game binary is committed.

| Original EE address | Original word | Observation |
| --- | --- | --- |
| `0x001853A0` | `27BDFF70` | Game-level initialization function entry; its address also appears in function tables at `0x002B7CAC` and `0x0032A464` |
| `0x001856B8` | `0C08B61C` | Direct `JAL 0x0022D870`, the only direct call found to native session initialization |
| `0x0022D904` | `0C08B30E` | Session initializer invokes link-enable helper `0x0022CC38` |
| `0x0022CC40` | `AF82B2E8` | Enable helper stores 1 to `-0x4D18(gp)` |
| `0x0022D914` | `0C09B10A` | Initializer calls original native `memalign` (`0x0026C428`) with alignment 16 and size `0x1000`, as the live instruction sequence supplies |
| `0x00185798` | `0C08B66A` | Game-level teardown invokes native session shutdown `0x0022D9A8` |
| `0x0022D9C0` | `0C08B312` | Shutdown invokes link-disable helper `0x0022CC48` |
| `0x0022CC4C` | `AF80B2E8` | Disable helper stores zero to `-0x4D18(gp)` |

The original startup instruction pair at `0x00100034` and `0x00100048` provides the initial `gp = 0x003579F0`. Hence `gp - 0x4D18 = 0x00352CD8`: the existing `link_stage.py` field named `link_enabled`. A full GP-relative load/store scan found exactly two writes and one read of that field in the original EE image, at `0x0022CC40`, `0x0022CC4C`, and `0x0022CC54`. This ties existing read-only PINE state observations to actual setter/clearer instructions.

Two separate earlier-location calls, `0x00102AA0 -> 0x0026E3E0` (original EE RPC initialization) and `0x00102AC8 -> 0x0026E530` (original SIF bind), confirm that EE driver setup has a separate call path from game-level session enablement. Their **runtime timing cannot be inferred from address order**. This analysis does not assume the SIF context is untouched until the i.LINK menu.

## Working hypothesis and boundaries

**Most promising interception candidate: the original `JAL` at `0x001856B8`**, *before* the game enters the native session initializer at `0x0022D870`. The call belongs to a game-level initialization routine rather than to the first PFIM call. An installer could eventually execute at this boundary, preserve the original call's ABI and return into the native session initializer with the already-tested 32 KiB EE adapter prepared.

This is an **execution-boundary candidate**, not an installed bootstrap. The static callgraph does **not** establish that it runs exactly once for each Arcade -> i.LINK transition, that no relevant PFIM is issued earlier on a parallel thread, or that the EE is in a safe allocator/JIT state. The existing original `0x1000` native session allocation is game-owned; borrowing it for bootstrap space is not permitted.

## Next controlled measurements

1. In a fresh disposable stock-PCSX2 instance, break or trace the game-side entry `0x001853A0`, the `JAL` at `0x001856B8`, and `0x0022D870`. Record which menu actions reach them, call counts on exit/reentry, thread ID, `sp`, `ra`, and whether the original helper sees `link_enabled == 0` before the call.
2. Correlate the execution timestamps with original SIF bind at `0x00102AC8`, the first genuine PFIM CallRpc site (`0x0026E8F0` or `0x0026EA00`), and read-only `sample_link_stage` transitions. Discard any candidate not strictly before dependent PFIM/PFIS activity.
3. For a disposable test only, stage an **independently owned** native bootstrap and test whether a single 32-bit word change at `0x001856B8` becomes visible to the EE recompiler. Do not extrapolate cache coherency from a readback. Preserve delay-slot effects, full guest context, and restoreability.
4. Only after that: prototype a guest-side `INSTALLING -> READY / FAILED` handshake, with original-call continuation on verified readiness; keep the existing 14-hook adapter and PFIM/PFIS/PFWE relay unchanged.

## Reproduce static analysis

From repository root, on private original CORE.GT3:

```sh
python -m research.gt3.transition_entry_audit /private/original/CORE.GT3
python -m unittest tests.test_gt3_transition_entry_audit
GT3_ORIGINAL_CORE=/private/original/CORE.GT3 python -m unittest tests.test_gt3_transition_entry_audit
```

The optional original-data test is skipped unless `GT3_ORIGINAL_CORE` is set. A complete original-data run passed five tests locally; the data-free suite passed four with one expected skip. Neither command connects to PINE, patches a game, or authorizes a live installation.

**Safety state: `safe_to_patch_running_ee=false`, `safe_to_install_adapter=false`.**
