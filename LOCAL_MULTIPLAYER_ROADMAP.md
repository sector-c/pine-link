# PiNE.LINK local multiplayer architecture roadmap — Revision 3

Status: proposed development direction on PR #36; not a release or a claim of new runtime support. Supersedes the assumption that Cobra requires managed cabinet preparation. Keep network transport deferred under [NETWORK_ROADMAP.md](NETWORK_ROADMAP.md).

## Objective
Direct attachment first: users configure independent emulator installations once, boot supported games normally and connect PiNE.LINK. The relay owns communication state, not emulator installations or saves. Where managed startup is required, use original executables and authoritative persistent data, with complete shutdown before preparation and after play before restoration. No live switching requirement.

## Evidence and scope
- TC2/TC3 and SS2 already use ordinary discovery (SS2 needs complementary native Link IDs). Preserve current behavior and qualification limits in README.
- [Cobra EX cold-boot report](reports/cobra-ex-cold-boot-admission-requalification-2026-11-29.md): native service-menu PCB assignment persisted after restart in Experiment C, which itself did not confirm Pair Play. A separate manual Linux retest demonstrated active EX cooperative gameplay using the explicitly enabled experimental phase-89 relay. Do not conflate these trials or infer default production support, arbitrary attachment timing, JP gameplay equivalence or Windows qualification.
- research/cobra_continuous_session.py accepts two local endpoints and detects revision/roles; hub/cobra_admission.py currently requires owned disposable processes. The managed driver and initialization/cleanup rules require review before allowing ordinary user-owned processes. Do not merely remove ownership gates.
- GT3 remains managed, pending native initialization and topology lifecycle qualification. Existing managed/disposable launchers are retained.
- [CM01 audit](docs/cabinet-manager-cm01-audit.md) documents supplied PCSX2 2.9.129 and PCSX2x6 0.2.22 Linux launch/path experiments. Cold-boot smoke tests are not linked gameplay or proof of new save preservation.

## Target operating modes
| Title | Preferred | Current scope |
| --- | --- | --- |
| TC2 / TC3 | Direct attachment | Implemented; existing qualification gaps |
| SS2 | Direct attachment with native IDs | Implemented experimentally |
| Cobra | Direct attachment with native PCB1/PCB2 | Manual experimental evidence; ordinary discovery pending |
| GT3 | Managed cold boot | Existing experimental implementation; simplify only after proof |
| Cabinet Manager | Optional convenience, original installations | Launch-in-place work pending |

## DA01 — Cobra direct-attachment feasibility and integration (P0)
- [ ] Audit ordinary discovery, arcade identification, Cobra session startup and ownership/cleanup gates; document the exact permitted attach window.
- [ ] Define native prerequisites: same qualified revision, complementary native PCB roles, separate writable SRAM/cards/NVRAM, distinct local PINE endpoints. No automatic persistent role rewrite. Document native service-menu setup.
- [ ] Verify read-only discovery and explicit admission of independently booted EX cabinets; reject wrong/mixed revision, duplicate role, duplicate endpoint, ambiguous process/VM identity and unready state.
- [ ] Separate connection/session ownership from emulator process ownership. Verify identity continuity, exclusive local connection and bounded initialization; do not terminate externally launched VMs.
- [ ] Integrate the existing Cobra driver via a trusted built-in engine/registry path; preserve current experimental phase-89 scope and safety gates. Begin explicit opt-in; ordinary auto-discovery is a later gate.
- [ ] Define safe disconnect, stop-write, cleanup, and restart behavior; if restoration is uncertain require complete cold restart rather than automatic reattach. Never use process termination as proof of save flush.
- [ ] Verify native roles and persistence, no PiNE.LINK writes to persistent emulator files, and correct behavior across standalone → shutdown → linked cold boot → shutdown → standalone.
- [ ] Qualify EX on Linux: repeated first-attempt readiness, Pair Play, independent gameplay, area transition, Continue, dropout/rejoin if supported, graceful exit and repeat session. Record native gameplay evidence, not only packet counters.
- [ ] Independently qualify JP; do not enable EX-only behavior for JP without evidence.
- [ ] Qualify native Windows manual launch and attachment. Run regressions for TC2/TC3/SS2 and failure cases.
- [ ] Promote automatic discovery only after safe admission and cleanup are demonstrated; document supported versions and remaining limits.

## CM01 — Finish capability audit (P0 for managed launch safety; parallel with DA01)
- [ ] Complete repository-wide copy inventory and scratch dependency call graph (CM01.01–.03).
- [x] Inspect supplied PCSX2 2.9.129 launch source (CM01.04, pinned scope).
- [ ] Finalize supported PCSX2x6 version/fork scope; qualify unknown builds or explicitly exclude them (CM01.05).
- [ ] Complete native platform verification of portable precedence and launch arguments; retain Linux evidence, test Windows, distinguish -gamecfg acceptance from actual settings application (CM01.06–.07).
- [ ] Complete .acgame storage-resolution qualification, including JP and platform differences (CM01.08).
- [ ] Obtain native filesystem write inventory and validate complete shutdown/recovery boundaries (CM01.09–.10).
- [ ] Finalize version/platform capability matrix, marking untested combinations unqualified (CM01.11).

## GT01 — GT3 managed launch and protocol qualification (P0)
- [ ] Preserve existing adapter initialization, topology, RPC and race lifecycle mechanisms.
- [ ] Resolve supplied vs effective data roots per qualified emulator version; support independent native portable installations without -datapath conflicts.
- [ ] Reuse original executable and authoritative independent storage; retain disposable test workflows.
- [ ] Implement safe cold-boot preparation/cleanup before permitting changes to real user data; use only necessary reversible settings.
- [ ] Verify reliable first-attempt connection, full linked races, post-race reentry, topology/membership behavior, clean shutdown and progress persistence.
- [ ] Evaluate whether a bounded user-managed startup window can eventually remove process-launch dependency. No commitment until proven.
- [ ] Qualify Windows independently.

## CM02 — Optional Cabinet Manager and profile convenience (P1, except safeguards required by GT01)
- [ ] Register independently located portable and standard installations; separate executable and cabinet identities.
- [ ] Read-only validation of effective data roots, storage aliases, BIOS NVRAM sidecars, SRAM and cards; reject conflicting writable storage.
- [ ] Launch original executables in place with version-aware adapters; preserve user settings and read-only assets.
- [ ] If temporary changes are necessary, require complete shutdown, journal field-level updates, restore after verified clean exit, preserve legitimate changes, fail closed on ambiguous recovery. Do not promise automatic recovery after an external manual boot following a crash.
- [ ] Support remembered profiles and optional shared executables where qualified; migration is explicit and non-destructive. Full-copy mode remains an explicit legacy/research fallback.
- [ ] UI presents Connect for direct attachment and optional managed launch, not a mandatory setup wizard.

## QA01 — Existing direct-attachment regression and release gates (P0)
- [ ] Preserve ordinary TC2/TC3/SS2 automatic discovery and native setup.
- [ ] Qualify supported revisions, sustained gameplay, transitions and cleanup on Windows/Linux as applicable.
- [ ] Separate title-specific readiness claims; no release certification from smoke tests alone.
- [ ] Verify no persistent filesystem changes by direct-attachment relay, no unexpected process disposal, no remote PINE access, no automatic session resumption after uncertain state.

## Ordering
DA01 and CM01 proceed in parallel; QA01 accompanies each change. GT01 depends on the relevant CM01 findings and managed-launch transaction safeguards. Optional Cabinet Manager enhancements (CM02) do not block Cobra direct attachment. LAN remains deferred; no network implementation changes in this revision.

No runtime change, new experiments, or qualification result is introduced by this roadmap.
