# Cobra release review checkpoint (2026-11-27/28 UTC)

**Status: research reviewable, not a playable production release.** Normal discovery remains read-only for Cobra. No writable .protocol registration or merge is authorized by these observations.

## Complete regression baseline

The user-supplied repository snapshots ran successfully with `python -m unittest discover -v`: main 132/132, feature 158/158. CTA research `python -m unittest discover -s tests -v`: 4/4. After the paired cabinet utility and research mailbox tests, PiNE.LINK feature passes 172/172. These are software regression results, not live gameplay certification. The exact new source blobs were compared with the remote branch after commit.

## Native failure isolated

Stock PCSX2X6 0.2.22 Linux, cold boot with original game on disposable PCB2 SRAM copies. Breakpoints on negative-return branches in native configuration:

| Revision | Branch | Preceding call | v0 | Taken destination |
|---|---|---|---|---|
| JP | 0x25E378 | 0x25B280 | 0xFFFFFDE0 (-544) | 0x25E484 |
| EX | 0x25E1F8 | 0x25B100 | 0xFFFFFDE0 (-544) | 0x25E304 |

Both paused with selector 1 and flags 1. The wrapper attempts interface lookup then falls back to an INET operation with selector 0x21. No verified symbolic meaning for -544. Original network hardware path remains unavailable; setting the cabinet selector cannot solve this. The stock emulator has no UE PCB implementation in its USB device registry. This does not independently establish the cause of the -544 error inside the IOP.

## Offline setup

`python pine_link.py --cobra-prepare-pair --revision jp --elf /local/CBRLOAD-1 /local/a/sram.bin /local/b/sram.bin --output-dir /new/pair`

Both emulators must be stopped. Tested duplicate and complementary inputs, exclusive output creation, write-failure and collision cleanup, source preservation, independent files, launcher dispatch. Tested the real original SRAM with verified JP and EX ELF lookup tables. Source template SHA-256 `4ed6aeefeaa7ca0afb40b62ce91a53ed8d0660c81d8726f4fe441f90dcc7412f`; resulting PCB2 `c7369b7039097735a9cd8db6e2b3e5eeb6adba8b58a23812e6d545c274169f78` for both. User still must install each file into its own emulator profile. No mounted-file lock enforcement or source SRAM revision/language inference.

## Alternative transport experiment

Handwritten guest code replaces the original 288-byte scheduler in a **private copy** of each locally verified CBRLOAD dongle. It substitutes role and completion flags, prevents creation of the original worker, and copies between game buffers and two staging buffers on the guest's EE thread. A single outstanding publication per direction uses distinct producer/consumer counters; the host publishes last and waits for acknowledgement. The host does not write active game RX. The copied scheduler and host prototype are under `research/cobra_mailbox`, not the normal registry.

All trials used stock emulator 0.2.22 Linux, independent fresh SRAM, local Unix PINE, normal running VMs, no save states or frame stepping. Two initial JP trials used a local proof harness; EX used the new guarded `Pair.begin`/`Pair.step` host, with an external one-second periodic guard rather than the `Pair.run` wrapper. Publication counts are not gameplay event counts. Guest acknowledgement confirms staging consumption only.

| Trial | Seconds after preflight | PCB1->2 pub | PCB2->1 pub | Guest RX acknowledgements total | Result |
|---|---:|---:|---:|---:|---|
| JP attract | 35 | 2009 | 2001 | 4008 | mode3, linked roles |
| JP selection | 105 | 5570 | 5514 | 11082 | mode3 throughout, linked attract and selection; co-op not entered |
| EX attract | 35 | 1961 | 1938 | 3899 | mode3, linked roles |

Both JP and EX showed the Japanese linked attract banner and respective Cobra/Lady labels. EX observed with the EX executable fingerprint, not inferred from display language. JP simultaneous coin/pedal starts on both cabinets entered player count selection but the two-player option was unavailable (both entered local player selection). Extra coins did not enable it in that trial. Later character selection screens were observed; no cooperative combat or successful join asserted. Staggered starts, exact join state transitions, and service-menu LINK ON 2 remain unverified in this transport. The longer trial showed timing drift and reduced emulation speed during menus; no claim of lockstep or all-packet delivery from the original game producer. The 35-second first JP trial ended with a screenshot utility error after data collection; later PIL screenshots succeeded.

Role flags alternated between base 1/9 and synthetic completion 0x61/0x69 depending on sampling phase. Game-layer mode3 and good-count 32 observed. The prototype is not a fix to native hardware initialization. Replacing the scheduler and reusing native networking storage is an architectural decision for research only, pending owner review; no production transport decision made.

## Acceptance gates

- Reproduce exact host on JP, prove correct staggered start and both local/remote gameplay actions, complete area and transition, then EX.
- Audit scheduler ordering, all other users of staging/control memory, aligned word visibility, packet loss and frame skew. Model tests do not prove guest concurrency correctness.
- Handle reset, save-state, disconnect, stale session, one-sided start, timeout and clean teardown. Current experimental cookie requires restarting both VMs; no hot recovery or live restoration.
- Choose supported production approach (guest adapter versus emulator-side implementation) and obtain review before any user-facing patch/transport activation.
- Finalize protocol schema, registry validation, automatic session startup and repeatable cross-platform regression. Windows and LAN untested. TC2/TC3/GT3 software regression passes; live retest not done.

Original SHA-256 after trials: CHD `2f3557d7014b353239aeffb04f0e2eb4e66afacc63a4a5a143e721ff84e784bc`, SRAM as above, JP dongle `5c957b24ee2571c324357121baf0f5be9df64948af5d335b24a749f55fbb7397`, EX dongle `aaaca41a454d0c4bab862c57feae19e41bb72db5df8ec02554ddfc24a3f5fd8f`. All unchanged against prior inventory. All trial processes stopped. No copyrighted game binaries committed.
