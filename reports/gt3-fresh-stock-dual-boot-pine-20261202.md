# GT3 PR #81: fresh stock dual-console original boot and PINE admission (2026-12-02)

## Scope and verdict

**PASS: two isolated unmodified stock PCSX2 2.9.129 processes booted original Gran Turismo 3 USA v1.10 and individually passed read-only PINE owner, original-identity and original-memory admission. PASS: uninstrumented stock GUI shutdown without force termination.**

**NOT TESTED/PASSED HERE: i.LINK installation, two-console linked race, two results screens, race/re-entry lifecycle, native guest cleanup, production integration, Windows, PCSX2X6 or full project regressions.** This session's baseline must not be conflated with prior instrumented research traffic or race evidence. PR #81 remains draft.

## Resources, extraction and environment

The mounted Sources collection supplied the 2-part `PS2-RevEng` and 7-part original GT3 game archives. Their concatenated 7z streams were inspected with libarchive; all 35 PS2-RevEng entries and the one 3,878,649,856-byte original GT3 USA v1.10 ISO extracted successfully. The stock `pcsx2-v2.9.129-linux-appimage-x64-Qt.AppImage` unpacked using `--appimage-extract`. A PCSX2X6 Linux AppImage, BIOS resources and auxiliary dependencies were also present but PCSX2X6 was **not** exercised.

Five recent experiment ZIP names listed for the task were **not present among the 14 currently indexed/mounted Project files**, so their actual runner traces, per-frame screenshots, and complete ZIP contents could not be revalidated in this session. Prior reports and machine-readable JSON committed to PR #81 remain available for comparison.

Linux/Xvfb displays `:171` and `:172`, independent `HOME`/XDG configuration, runtime, cache and data paths, distinct `PINESlot` numbers 28011/28012, Mesa llvmpipe software graphics and original game ISO reused in place. Both configs had `EnablePINE=true`, `EnablePatches=false`, `EnableCheats=false`, `EnableWideScreenPatches=false`; no experimental `.pnach` was installed. A host-local cubeb/audio dialog needed dismissal in the GUI; ordinary setup issue only.

## Original cold-boot observations

| Check | VM0 | VM1 |
| --- | --- | --- |
| Process PID in this disposable run | 1031 | 1043 |
| Emulator | stock PCSX2 2.9.129 | stock PCSX2 2.9.129 |
| Game ELF | `PBPX_955.03` | `PBPX_955.03` |
| Original CRC | `8AA991B0` | `8AA991B0` |
| ELF entry executed | `0x01000008` | `0x01000008` |
| Unix PINE owner PID | 1031 | 1043 |
| PINE game identity | `pbpx-95503/8aa991b0/1.10` | same |
| PINE running state | 0 | 0 |
| Original i.LINK JAL at `0x001152CC` | `0x0C0453F0` | same |
| Original delay at `0x001152D0` | `0x0200202D` | same |
| Original heap limit field `0x003531D0` | `0x004B2C0C` | same |
| Original heap arena field `0x003531C8` | `0x004B2C10` | same |
| Original driver pointer `0x00352CB8` | `0x0094D530` | same |
| Idle-state sentinels | all expected zero | all expected zero |
| Guest memory writes by checker | zero | zero |

Each PINE socket's `SO_PEERCRED` Linux PID matched the exact fresh stock process; duplicate sockets, owner mismatches, wrong identity and changed original instruction words are rejected before admission. GUI images from both actual guests independently showed GT3 intro credits with stock renderer overlays, not a linked race.

Emulator logs distinguish **three built-in GameDB patches discovered** from **compatibility patches not enabled**. GameDB discovery is not evidence that an external research patch was installed.

## Tests and shutdown

`python -m unittest discover -s tests -p test_gt3_readonly_dual_boot_preflight.py -v`: **9 tests run, all 9 passed**, no skip. Synthetic cases: happy path without writes, owner PID mismatch, changed dispatch, unexpected identity, paused VM, missing original driver pointer, malformed reply length, duplicate socket/PID and invalid cohort size.

Both stock processes were closed by GUI **System > Exit > confirm** and naturally exited. Their independent logs contain `NVRAM saved` and `Releasing host memory for virtual systems`; the owned PIDs disappeared without SIGKILL. Their two Xvfb hosts were also stopped. This verifies only **stock uninstrumented shutdown**, not instrumented/native relay cleanup.

The complete PiNE.LINK regression suite **was not executed**: the sandbox's shell could not resolve `github.com` to clone the current repository. GitHub's connected application could fetch and commit individual files; it was used to commit the new code, tests and documentation, but a complete reproducible local checkout of main/PR was not available. This limitation also prevented fresh PR82 full-suite conflict qualification. GitHub Actions on the latest PR branch revision must be checked separately; no CI success is asserted by this report.

## New branch contributions

- `research/gt3/readonly_dual_boot_preflight.py`: read-only Linux-owned PINE and original-CORE admission; complete regression-tested implementation, Git blob `ecbbf2330d9379ffe9dca64328e1219d418d6081`.
- `tests/test_gt3_readonly_dual_boot_preflight.py`: nine synthetic fail-closed tests, Git blob `0b93c42573869f012ba0610329d1e41178fef1f0`.
- `docs/games/gran-turismo-3/research/gt3-stock-dual-boot-pine.md`: independently reproducible environment and command instructions.

This is a **small positive verification contribution** to PR #81, not production activation. The new helper does not install or modify original hooks, engage the native relay or alter normal PiNE.LINK startup. The temporary experiment-only workflow used to investigate a possible artifact transport path was deleted from the PR branch and does not belong in the final diff.

## Remaining required qualification gates

1. Restore an executable, full source checkout and the latest experiment ZIP runners; reconcile the 12 main-branch commits not incorporated in the original PR comparison, including PR #82.
2. Run actual current importable fileless/guest-owned code end to end with the untouched original GT3 ISO and two stock guests; validate hook/allocator ownership, JIT visibility, error teardown, and original network calls.
3. Prove **both** consoles are genuine competing players, not presentation cameras; capture both independent player HUD and original results for two completed laps.
4. Allow full natural linked-menu return; finish a **second two-lap linked race on both consoles without any VM restart**.
5. Verify normal cancellation, disconnect/reset and instrumented application shutdown without ambiguous outstanding hooks or resource leaks.
6. Run complete GT3 and PiNE.LINK regression suites, baseline comparison, Cobra/card reader/printer/hub smoke checks, and GitHub Actions on the exact qualified final commit.
7. Only after those results, integrate production route/config and documentation, mark PR #81 ready for review, and merge with repository owner's authorization.

Cross-reference older independent experiment reports: [first AI-driven two-lap result](gt3-fileless-original-ai-two-lap-results-live-20261202.md), [natural results exit and second race entry](gt3-fileless-completed-race-return-and-second-race-20261202.md). Those older reports explicitly **do not** prove second-race finish or independently finished Console 2.
