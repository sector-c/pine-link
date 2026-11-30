# GT3 managed installer: first live dual-console attachment and i.LINK settings

2026-11-28. Linux, stock PCSX2 2.9.129, original USA 1.10 ISO, disposable local profiles. Research only, no production activation.

## Source and offline qualification

The uploaded complete branch ZIP passed its integrity test and identifies commit b1383b1c2a69c421d929d424dd8337707984f50e. Python 3.13.5 full unittest discovery passed 309 tests. The exact committed managed installer, including all four orchestration tests, was available. The actual managed guest builder produced identical ELFs on repeat builds at two distinct candidate arenas; each code segment was 1792 bytes and each late-PFIM integration plan contained 14 hooks.

The checkout lacked Pine.words()/write_words(), although the installer and resident host require them. Imported the existing implementation and seven batch tests from feature/gt3-research-integration rather than inventing another client. Verified local Git blob hashes cc79e976ec8b0b369e0fa7b6c1be1ad6a2ea1105 (pine_sol.py) and deaa5af2f7274133286bc8196ee60d62e3679999 (tests/test_pine_word_batches.py), matching the remote integration source. Full local unittest discovery after reconciliation: 316 passed in 1.539 s. Research-only source snapshot, not merged-main qualification or GitHub Actions CI.

## Live trial through the committed installer

Recovered PCSX2 and local BIOS from supplied archives. The 3,878,649,856-byte original GT3 ISO SHA-256 matched 0946bb943a766d0afe057fbff5aa96132b16a797f3e3edc985a3b6d2f3afee0e. Two owned PCSX2 processes used separate local profiles, Xvfb displays, software renderers and local PINE sockets. Game compatibility fixes/patches were disabled. A bounded private launcher used original keyboard controller input and the actual committed ManagedGt3Installation class (blob ab2d8006e98683d32e5d029893f52dad89831057), not a reconstruction of its installation or host logic. Both VMs passed all 14 original executable anchor checks. After the native driver pointer appeared, both VMs were paused and verified through PINE. The actual installer reserved arenas, built/audited the adapter, installed/read-verified the hooks, and attached FullResidentHost while paused. It returned active successfully. Resumed using original emulator UI input and used native title/Arcade/i.LINK menus. Both reached i.LINK Battle Settings with distinct Console IDs 2 and 1.

Last retained host snapshot (counts are sampled, not lifetime totals):

| Metric | Value |
|---|---:|
| Resident host polls | 3036 |
| PFIM completions peer 0 / 1 | 94 / 93 |
| PFIS completions peer 0 / 1 | 0 / 0 |
| Published callbacks | 20 |
| Coalesced key announcements | 173 |
| Worker ready | true / true |
| Worker heartbeats | 5495 / 5483 |
| Topology generation | 2 |

The trial ended at its bounded deadline before verified Compete/Compete selection or on-track gameplay. No PFIS or race completion evidence. The supervisor returned all_guest_processes_exited=true, host_detached_after_disposal=true, native_arena_hot_free_performed=false. Both emulator exit codes were -9 (forced termination fallback, not graceful guest shutdown). Cgroup OOM kill count remained zero. The process-lifetime containment path is demonstrated, not safe hot unload or general JIT coherency. No active registry changes.

Local retained managed-probe.log SHA-256 4821b44b2444576123c18aaff43f801a08cad207951697600d6d37c2596efac1. No ISO, BIOS, emulator, screenshot or proprietary game assets are committed.

## Remaining gates

Repeat through the committed installer with a longer gameplay window, select Compete on both, demonstrate genuine PFIS exchange and complete a race with matching results. Verify repeat installation and graceful process shutdown or explicitly qualify the fallback policy. Run integrated-main regression and CI; retain experimental opt-in only after acceptance gates. Windows and larger configurations remain unqualified.
