# DA02: live positive native recovery with a pending callback expectation

2026-11-30 America/Phoenix. Stock PCSX2 2.9.129 Linux, original GT3 USA v1.10, independently launched disposable scratch VM. Source checkpoint `9fcf94be1c26d8d8508ae6621a59d2ba671312c4`. No new product or guest implementation changes.

## Result: PASS (controlled research qualification)

One persistent HubManager and recovery coordinator, same stock emulator PID 17535, start ticks 431317, PINE endpoint 7651 and socket device/inode (27, 1311737), across two active native sessions. Initial and replacement 3952-byte retirement residents used the same native adapter address 0x00A24140 and independently reserved bootstrap address 0x00FCF840. Generations 2351035707 (0x8C21F53B) and 2351035708 (0x8C21F53C). The first active worker gave native STATUS ACK 1 and exactly matched all 76 native status bytes. Host expectation ID 2 was established but deliberately **not published**. Native GUI load of original preinstallation savestate succeeded, restoring all 14 original hooks and original signatures. The collector faulted on changed executable evidence; old lease and receipt/scope revoked and exactly one pending expectation abandoned. The hub released the old session, observed the cooldown, and rediscovered the same live original GT3 VM. Request-to-release (including UI latency) 1.276 s; release-to-rediscovery 2.249 s. The external disposable setup deliberately closed the unleased IPC connection before reinstallation; no concurrent IPC client. The separately qualified installation returned RTOK, restored malloc, verified all 14 proposed hooks and observed zero EE CPU scheduling during initial staged reservation. The hub remained alive but was not ticked during the explicit external installation. It did not install anything itself.

After manually confirmed Arcade Mode / i.LINK Battle entry, the replacement native worker advanced its heartbeat and the same hub admitted a new observational lease (session 2, node/connection generation 3). Old scope rejected. A separately authorized scratch-only publisher sent a different synthetic two-member STATUS payload through the single test connection; replacement ACK ID 1 matched its generation and exact 76-byte native effects. No production publication authority granted. Hub closed, independent new PINE client verified the same running GT3 and process/socket identity. End-to-end recorded 48.6676 s including deliberate human-paced menu navigation, not automatic recovery latency. The separate scratch harness subsequently requested graceful emulator shutdown; native shutdown and resource-release messages observed, exact exit status not retained. OOM/kill counters zero.

## Preliminary trials and limits

Initial setup wait timed out before introductory FMV was skipped; actual native allocator rendezvous later occurred and the already staged scratch candidate completed without repeated hook write. First continuous recovery trial with generations 2351035706/2351035707 passed old native ACK, abandonment and original state rediscovery, and completed second installation but timed out because scripted menu input missed i.LINK Battle. This failed trial is retained; only the successful repeat is counted as end-to-end qualification. Second trial manually confirmed game menu selection. Host callback cancellation of an unpublished expectation is not proof of canceling a published or executing guest callback. New and old address equality was observed, not assumed. No deliberate old-generation callback was published in the new live trial; stale host scope rejection was live, earlier guest replay rejection remains separate qualification. No trusted VM epoch or detection of indistinguishable savestate replay; no arbitrary hot-install, production auto-attachment, automatic guest install or two-emulator multiplayer. No fresh full regression suite run, because code unchanged. Keep PR draft. Next target: two real disposable GT3 emulators using qualified native adapters, with actual peer traffic and race progression rather than synthetic topology alone.

## Regression/source verification

51 focused tests executed and passed, zero failures/errors. Nine relevant local source Git blobs matched the PR checkpoint:

- `hub/manager.py`: `cbde32236f22fdfec91961e637640e5dffaa53bd`
- `hub/gt3_native_recovery.py`: `4513c339211ab57b40bae9a31a2c4aa6185b4eb4`
- `hub/gt3_native_lifecycle.py`: `aa19e6893757c9bba880ab8fa0ffde693ecd64ea`
- `research/gt3/native_lifecycle_evidence.py`: `c1b5c7c95cd3b9eec80ec9b2dcea0e2504164a9b`
- `research/gt3/callback_retirement.py`: `0cf00b5e0f009b3c0e09666b72b7e248722b05b8`
- `research/gt3/native_retirement_candidate.py`: `a92e863a16bff0146ad455707a03c95eb76cb903`
- `research/gt3/guest/native_alloc_retire_on_success.S`: `8d4d7fa3750d3b75d3400421d877247f511ab0f2`
- `research/gt3/guest/guest_commit_recovery.inc.S`: `043f255a3fb22f882314d81d5e653bc62e930b57`
- `research/gt3/guest/guest_boot_retire.inc.S`: `416ff2a75331300291f52b4a3cea8adf83ff7b9a`

Evidence ZIP: `gt3-da02-positive-recovery-evidence.zip`, SHA-256 `92fb66f219a2d0df87912a6d9b56a188e7db51e08a0c7beebfab3262073e6c1b`, 13 entries, verified manifest. Includes positive and preliminary trial results/logs, setup metadata, focused test log, screenshot and emulator log; no proprietary media or emulator binary.
