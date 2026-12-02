# GT3 original seven-word permanent CORE gate: recovered conversation evidence

Source: user-supplied extracted transcript `Pasted text(4).txt`, December 2, 2026. This is a contemporaneous narrative of the original experimental session, **not the lost source code, patch file, machine-word dump, or a new independent execution trace**. Preserve these values as historical leads for PR #81, not as verified executable bytes.

## Original experimental gate, according to transcript

| Property | Historical description |
|---|---|
| Gate location | `0x00285824` |
| Gate size | seven original CORE instructions |
| i.LINK dispatch instruction | `0x0C0A1609` (JAL to `0x00285824`) |
| Preserved original dispatch delay slot | yes |
| Reserved GT3 global heap boundary | `0x004BAC40` |
| Readiness pointer before host installation | zero |
| Unarmed first i.LINK selection | guest status 0, zero original hooks rewritten; fallback to original `runILink` |
| After payload upload and arming | status 0, zero hooks rewritten |
| Later i.LINK selection | status 2, all 13 original-site replacements verified |
| Cache coherency proof | guest-side single-callsite restoration: original word `0x0C0453F0`, `FlushCache(0)`, later selection retained original behavior |

The source says a *bootloader design* installed the gate into original CORE before `ExecPS2`. Therefore this transcript supports **stock/unmodified PCSX2 executable and original unmodified disc**, but **does not prove a zero-patch or pnach-free boot**. Do not use the term "unmodified emulator" to claim that the guest memory was never modified.

## Comparison with reconstructed, live-tested PR #81 candidate

| Property | Historical lost path | New reconstructed path |
|---|---|---|
| CORE gate | `0x00285824`, 7 instructions | `0x0028E760`, 8 instructions |
| Dispatch | `0x0C0A1609` | `0x0C0A39D8` |
| Ready/fallback | zero -> original; armed -> guest installer | exact readiness comparator -> original or installer |
| Original hook writes | guest-owned 13-site transaction | guest-owned 13-site transaction |
| Evidence | transcript + archived earlier reports | reproducible MIPS assembly, tests, later stock PCSX2 live runs |

The alternate gate is an excellent static-research lead. It is **not** grounds to replace the new gate: no original seven machine words, provenance for the original cave's ownership/lifetime, or full patch source appear in this supplied text. The current reconstruction has independently demonstrated unarmed fallback and no-pause native PFIM/PFIS traffic. Avoid conflating the two implementations' machine-code checksums.

## Previously demonstrated multiplayer/reentry

The transcript reports original no-pause status 2 on both guests, 13/13 runtime hooks, two ready native workers, and sustained PFIM/PFIS traffic. One two-console race recorded **10,948/10,948** native RPC completions, PFIS **3,481/3,482**, zero PFIS error replies; these metrics agree with the separately committed earlier traffic report. Both GT3 instances reached Super Speedway. The lead car later reached 94 mph but did not complete lap 1. Following that **aborted** race, the same connected emulators returned to linked-race setup and launched another attempt without process restart.

This is **restartless return-to-setup evidence after cancellation**, not verified first race completion, results page, successful second race, or clean post-results lifecycle. It should be used as a targeted regression scenario for any PR #81 launcher and session tracker: leave guest hooks and fixed peer cohort intact across an abandoned race, and do not restage/rebind the hook inventory.

## Next verification actions

1. Derive exact original seven words only if original source/evidence is recovered; otherwise label it an alternate historical design.
2. Cross-check `0x00285824` against original CORE bytes/section ownership and indirect references before any new gate experiment.
3. Preserve the independently verified reconstructed gate as the baseline while adding owner-managed opt-in startup, fault injection, and teardown testing.
4. Validate an aborted race -> same-cohort setup -> subsequent PFIS cycle on the reconstructed path, and separately qualify true results-screen transition after a completed race.

No original copyrighted game code or private archive was committed as part of this note. No runtime guest or main-branch behavior is changed.

## Independent original CORE static cross-check (new)

The user-provided decoded original CORE from the private GT3 disc was independently inspected. SHA-256: `e7a00af1e924711e2441c9c0c00ad3a1f4b3f8b251cafac644a94d059abf3645` (2,437,603 decoded bytes).

- Original memory `0x0028581C`: `0x03E00008` (`jr ra`); `0x00285820`: `0x27BD0020` (stack restore in the branch delay slot).
- Original memory `[0x00285824,0x00285840)`: exactly **28 zero bytes**, matching the transcript's 7-instruction gate size.
- The next original word at `0x00285840` is `0x24030000` (entry of the adjacent syscall-style veneer); therefore the historical gate window ends immediately before live code.
- A scan of the entire 2,437,603-byte decoded CORE, over aligned instruction words, identified **zero direct J/JAL or recognized immediate-branch targets** and **zero exact literal 32-bit pointers** into `[0x00285824,0x00285840)`.

This is strong static support for the **location and fit** of the historical seven-word design, not confirmation of its exact seven machine instructions or proof of safe runtime installation. Indirect dispatch, nonliteral pointer construction, layout-specific accesses and runtime lifecycle remain unverified. The newly reconstructed eight-word gate is independently live-tested and should not be replaced without a comparative live qualification.
