# GT3 USA 1.10 research integration gates

2026-11-28. Research only; no automatic activation, no claim of an unmodified-ISO linked race.

## Reconciliation

The integration branch starts from main 452d83fddfa589fae3b54665e3d25f4a7973d3cd and imports the GT3-only file changes from research edf19e00a45a0e831da8e1c8d02d4c4460b56ff6. The forward and reverse branch comparisons had no intersecting changed paths. The SS2 and Cobra profiles, supervisor and protocol registry are preserved. GT3 remains under research/gt3 and outside the active registry.

## Source media checked in this session

The seven supplied split 7z volumes joined successfully and contained a 3,878,649,856-byte ISO. Read-only inspection of the first ISO sectors confirmed ISO9660 volume GRANTURISMO3 and SYSTEM.CNF BOOT2 PBPX_955.03, VER 1.10, VMODE NTSC.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| PBPX_955.03 | 274836 | 00a9bec4b54ff2557c3f362de935d4416456f6a979bcd15db94ca500720c7d3b |
| CORE.GT3 | 887311 | fdcea2aa43231873592adee0fb96499f2e40979e0269191af1eafcf95da12b0b |
| ILINK.IRX | 141493 | d4e054ecfc8c5ea0b6647f2674455ec0592b65456a3b70d25baef4db084d5cd4 |
| PDI1394.IRX | 13945 | 72036438c02856ee2d3a6d01fbc4149b9be2fc3a52abb435717792193c421f3f |

CORE.GT3 matches the original hash in native-patch-plan.json. Subsequent full ISO extraction and SHA-256 verification matched the expected hash 0946bb943a766d0afe057fbff5aa96132b16a797f3e3edc985a3b6d2f3afee0e. A working PCSX2 2.9.129 and BIOS were recovered from the nested TC3 source archive. No game assets, ISO or BIOS are committed.

## Shared PINE integration

FullResidentHost and the research mailbox adapter need ordered words() and write_words() methods. The public PiNE_GO implementation now offers these methods with bounded batches, prevalidation of all addresses/values, strict result length checks and no automatic retry. These are non-atomic operations. Seven targeted synthetic tests passed in an isolated local copy of the exact main client with the new methods. They do not prove live emulator behavior or complete project regression. No default CLI behavior changes.

## Remaining acceptance gates before activation

- [x] Live two-VM stock Linux PCSX2 research test using late-worker/full14 with opt-in session-key coalescing and the host resident before resume. Private reconstructed harness; not production installer qualification.
- [ ] Independently confirm both guests have reached i.LINK settings, selected Compete and reached course selection; do not count menu input alone.
- [ ] Log genuine per-peer 124-byte PFIS requests, 992-byte replies and original guest retirement; distinguish future/failure markers from actual frames. Capture advancing game sequence and evidence of peer vehicle movement.
- [ ] Complete a race, compare results and verify sustained cross-peer state and collision behavior.
- [ ] Qualify installation ownership, runtime JIT coherency and disconnect handling. Until a quiescence barrier is established, terminate all disposable emulator processes before detaching; never hot-free native memory.
- [ ] Verify complete merged branch regression and GT3 guest-build CI. Test ordinary menu reentry, then Windows and larger configurations.
- [ ] Only then review a supported protocol profile and automatic CLI activation. Keep unrelated protocols intact.

The [research reports](../research/gt3/DYNAMIC_INSTALL.md) contain the positive and negative live evidence. The 28084/28085 no-echo attempt never reached i.LINK and cannot validate the forwarding hypothesis. The [28101/28102 live test](../reports/gt3-integration-live-28101-28102.md) reached course and vehicle selection on console ID 1 while the other waited. Both workers were active, both recognized two nodes, and 1,151 redundant controls were coalesced at the last snapshot; no PFIS or linked race was observed. Later callback traffic rose again. The remaining race and lifecycle gates are still open.
