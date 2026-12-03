# GT3 no-pause reconstruction: live race PFIS qualification (2026-12-02)

**Milestone passed: cold-boot reconstructed gate + guest-installed 13 native hooks + two-console original PFIS race traffic on unpaused stock PCSX2.**
**Not passed: two independent controllable HUDs, two-lap finish/results transition, same-session repeat race, general/production activation.**

## Original media / environment

- Original USA GT3 v1.10, PCSX2 2.9.129, private complete ISO; two fresh, owned, disposable Linux/Xvfb PCSX2 profiles, software renderer; separate PINE Unix sockets and separate input displays.
- ISO SHA-256 `0946bb943a766d0afe057fbff5aa96132b16a797f3e3edc985a3b6d2f3afee0e`. Original BIOS digest `f4c948e61a291d4b3f92a141e550cf8357204287a31ff784caccbedaef910c9d`. Original boot/CORE digests already recorded in the preflight report.
- A new 22-word boot handoff candidate reserves `[0x004B2C40,0x004BAC40)`, copies the compiled 32-byte gate from the bootloader into original CORE address `0x0028E760`, redirects original i.LINK dispatch at `0x001152CC` and continues into the original ExecPS2 wrapper. It was applied via a research pnach to each **private** fresh profile, never main. Candidate boot stub SHA-256: `fb69f2c4740480daa30958e2a59afb127bac9e1f12ac146c53f952ed30947508`.
- The gate is the previously committed 8-instruction exact-readiness comparator (SHA-256 `9790add573e0336a00935959646a14ef71ade3dc54f79191de2d7ba82cae52d6`).
- Host staging builds the original aligned native adapter with the reconstructed 13-site guest transaction into a 2,468-byte payload, SHA-256 `d8b4d43029b11f30d64aa49b0f309344aa0c988ad45fb9ab503aced00e79baee`. The earlier 1,792-byte base adapter checksum alone is **not** the executed guest installer.
- The linked transaction candidate is 632 bytes, checksum `c8f70b4b7f325b449e01422f8cecfbe9ab40c0bac367e0d703fc3888960cec61`.
- The evidence runner uses a temporary compatibility import layer to connect the recovered `AutoReservedHost` source to reconstructed components; **it is not the exact lost historical installer, nor a production startup implementation.**

## Live sequence

1. Independent unarmed cold-boot fallback trial: the persistent CORE gate survived boot; with readiness=0 and status=0, selecting i.LINK preserved all original 13 hook words and the user interface remained responsive. No unarmed execution was observed.
2. New clean pair launched with no pause inputs. Both game identities and process ownership checked via PINE and socket peer credentials. Both original drivers reached idle pre-link readiness. The host verified all original instructions and zero reserved memory before upload.
3. Host uploaded full resident payload with readback; both READY addresses armed only after both uploads; both STATUS remained zero. `AutoReservedHost.attach()` succeeded before either guest executed its installer, reporting `preinstalled_peers=0` and `cohort_size=2`.
4. First Arcade i.LINK Battle selection executed the **guest-side** installer. Both statuses advanced to 2, both native workers became ready, and initial 4/4 PFIM requests completed without host original-code writes or emulator pause.
5. Second i.LINK selection entered the original settings UI: Console ID 2 on peer 0, Console ID 1 on peer 1. The Compete selection led to an original Super Speedway track selection on Console ID 1, while Console ID 2 displayed Waiting.
6. Console ID 1 selected Super Speedway, Class C, Altezza RS200, automatic and Racing setup; visible lap 1/2 HUD reached, and a test throttle hold moved the car at 19 mph. Both peers submitted original PFIS frames and host completed them.
7. At final explicit stop (t=436.505 s): status `[2,2]`, both native workers ready, **8,507/8,507 native RPC completions**, 3,456 callbacks, original PFIM counts `1,733/1,721`, original PFIS counts `2,527/2,526`. Every PFIS frame was submitted and completion published: **5,053/5,053**, with **zero failure, future or cancelled PFIS replies** on either peer. Topology generation=2; no reported host fault.
8. The exact owned PCSX2 processes were terminated and reaped before PINE host closure. Both required SIGKILL after a 5-second graceful termination window (exit code -9); **do not describe as clean graceful emulator exit**.

## Limits and integration action

- The second console exchanged PFIS but showed a cinematic/broadcast-style camera, **not** an independently confirmed controllable HUD. Do not claim two independent cars drove or finished.
- No completed lap, two-lap results, repeat battle in same cohort, restaging, process hot detach or independent PCSX2 JIT invalidation proof beyond this successful original race control flow.
- The boot pnach uses a newly reconstructed bootloader handoff/copy; its cave placement and ABI remain research-qualified only despite this positive run. Staging currently requires tightly controlled owned profiles and a hardcoded local test runner. No production launcher or main-branch settings changed.
- Keep the active default pause-gated route. Next: move the live-verified candidate bootstrap, staging and recovered host behind an **explicit, owned, disposable, experimental opt-in**, with cold-boot negative tests and robust teardown before considering production graduation.

Evidence bundle supplied in the same conversation: `gt3-reconstructed-no-pause-pfis-race-20261202.zip`, SHA-256 `3be3f37e9ce038579bdce7b85cefe22adbb22a84b16fa1cc495f1b70b5c7eec0`. Includes owner runner, trace, final counters, screenshots, source assembly and private pnach; excludes original GT3 ISO, BIOS and emulator binaries. This evidence package is **not** stored as a GitHub binary in this PR.

Regression checks for the already-committed reconstructed offline model, contract, gate and transaction remain 39/39 passing.

## Importable reconstructed research integration

The exact 2,468-byte candidate is now assembled by [automatic_guest_hook_transaction.py](../research/gt3/automatic_guest_hook_transaction.py), and the eight gate words are compiled and checked by [permanent_core_gate_boot.py](../research/gt3/permanent_core_gate_boot.py). The original recovered [AutoReservedHost](../research/gt3/auto_reserved_host.py) and its 12 tests are also restored as active research files, byte-for-byte identical to the preserved archived text snapshots.

New [experimental_permanent_gate_stage.py](../research/gt3/experimental_permanent_gate_stage.py) performs preflight on both owned Unix-PINE guests, confirms the original idle driver twice, verifies blank owned arena and all 13 original words, uploads both code packages with readback **before arming either guest**, then writes the two READY pointers. Tests verify no host original-code writes, wrong-owner/revision rejection, partial upload rejection and arm order. This staging module models the live runner's verified procedure but **was not itself used in the completed live run**; its production integration remains to be exercised with fresh live guests.

The exact experimental pnach is preserved as [8AA991B0.reconstructed-no-pause.EXPERIMENTAL.pnach](../research/gt3/patches/8AA991B0.reconstructed-no-pause.EXPERIMENTAL.pnach) rather than a default PCSX2 cheat filename. It must never be activated automatically for normal PCSX2 profiles. The original source was compiled and tested on Linux, not Windows. The bootloader's overwritten instruction storage and process-termination behavior require additional qualification before default enabling.

Focused research suite after restoring importable host and candidate staging: **62 tests passed**, no failures. This does not mean all existing repository tests pass or substitute for an end-to-end live run of the new staging module.

## Broader local regression comparison

The original supplied `pine-link-main(17).zip` extracted to a new untouched directory ran **1,379 tests: 13 errors, 2 failures, 17 skips**. The updated local research checkout ran **1,441 tests: the exact same 13 named errors, the exact same 2 named failures, 17 skips**. The increase is the 62 newly reconstructed/importable research tests, all passing. This is a regression-neutral result relative to that supplied checkout; it does **not** claim a clean full-suite run or CI against the current remote main branch. No new emulator run was performed with the newly factored staging module after the completed live proof.
