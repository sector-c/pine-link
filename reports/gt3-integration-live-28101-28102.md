# GT3 USA 1.10 dynamic integration live test (28101/28102)

2026-11-28. Research-only, disposable local emulators. Original image unchanged.

## Inputs and setup
- Stock Linux PCSX2 2.9.129 recovered from the supplied TC3 archive; two fresh independent profiles and Unix PINE endpoints.
- Full 3,878,649,856-byte original ISO SHA-256: 0946bb943a766d0afe057fbff5aa96132b16a797f3e3edc985a3b6d2f3afee0e. Matches the expected source hash. Both VM identities PBPX-95503 / 8AA991B0 / 1.10.
- Reconstructed private experimental harness using repository adapter/late-worker assembly, native heap reservation, mailbox host, RPC bus and opt-in SessionKeyAnnouncements. Not the production installer or an end-to-end test of FullResidentHost.
- Both paused VMs passed original code checks, reserved native 32 KiB heap regions, loaded 1488-byte relocated guest adapters, and read-verified fourteen hook words per VM. Host attached before resume. Periodic identity/hook/heap checks remained active.

## Observations
At 142 seconds both workers were ready, heartbeats advanced, and both guests reported native node count 2 and mask 3. Both entered i.LINK Battle Settings, displaying distinct IDs 2 and 1. Compete was selected via game UI, followed by countdown and waiting. Console 1 reached Super Speedway course selection, Class C, Altezza RS200, automatic transmission and Racing/Drift choice; console 2 remained on Waiting during these screens. Following final choice, console 1 waited and console 2 began a black-screen transition. Neither was observed driving.

| Host time (s) | PFIM completed A/B | PFIS completed A/B | PFWE callbacks | Coalesced |
|---|---:|---:|---:|---:|
| 142.25 | 2 / 2 | 0 / 0 | 10 | 0 |
| 178.32 | 705 / 315 | 0 / 0 | 14 | 1012 |
| 184.34 | 848 / 317 | 0 / 0 | 20 | 1151 |
| 234.44 | 848 / 325 | 0 / 0 | 28 | 1151 |
| 238.45 | 1005 / 483 | 0 / 0 | 339 | 1151 |

These are sampled counters, not final exact totals. At last snapshot both node masks remained 3; sequence remained zero and PFIS request counts were zero. Callback counts rose again during the last transition; payload capture was limited to the first 20 requests per lane, so the cause of the later traffic is not established. Need capture of the distinct late-stage control traffic before extending coalescing. The first 40 logged requests included 38 identical session-key announcements and 2 reset selectors. The existing coalescing hypothesis is supported for those duplicate announcements by live evidence, not a universal control policy.

The bounded trial ended at 240 s. SIGTERM requested for both disposable VMs, followed by host socket close; subsequent process checks confirmed both VMs and host exited. No hot free attempted, no safe detach/quiescence claim. Cgroup OOM and OOM-kill counters zero. Earlier attempt had an ELF symbol parsing error before writes; simultaneous initial emulator startup also encountered a shared GS memory collision, avoided by sequential launch.

## Remaining
- Reproduce with sufficient time beyond car selection, capture late control types, and verify genuine PFIS send/reply retirement and linked driving.
- Qualify repeatable menu reentry, teardown/ownership, JIT coherency and Windows.
- Run full integrated CI. Keep the active registry unchanged and PR draft.

No game, BIOS or emulator binaries are committed.
