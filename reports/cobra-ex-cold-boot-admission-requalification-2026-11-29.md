# Cobra EX cold-boot admission and phase-89 requalification

2026-11-29 | Scope: stock PCSX2x6 v0.2.22, original EX, local Linux manual research launch; not the Windows portable Cabinet Manager.

## Conclusion

Cold-start Pair Play is demonstrated again using independent reconstructed EX profiles. The original phase-89 fix in [PR #24](https://github.com/sector-c/pine-link/pull/24) is sufficient for the observed successful run. The research relay Git blob on main and the tested local file both equal `47d26cc1474a28e74cde3f5a09b1ec04dbdcacf4`. No new relay behavior or default-on support is introduced.

Earlier failed selection trials conflated visible warning text, link recognition, menu choice and cooperative eligibility. The red Japanese warning was still visible when the right-hand cooperative card was successfully selected. Its exact rendering condition is not established; do not infer a disabled link from this warning or phase 53 alone. Phase 53 is a linked player-count selection handler, not proof of a solo commitment.

## Controls and diagnosis

- Swapping PCB1/Cobra and PCB2/Lady between emulator instances reproduced the earlier selection outcome. Native role assignment and endpoint ordering were not sufficient to explain it.
- Original service menus reported LINK OFF when disconnected and LINK ON 2 when the relay was active. LINK is observed status, not a demonstrated editable permission setting.
- Experiment C began with identical copies of original SRAM. The second role was assigned using the native service menu and persisted through a cold restart, without invoking the SRAM preparation helper, Cabinet Manager or standalone CBRLOAD. The native change included four additional bytes beyond role/checksum changes. The selection attempt still did not confirm Pair Play (10,572 receipt events, initial counters 410/406). The earlier description of this screen as definitively disabled is superseded by the subsequent read-only eligibility and successful input evidence.
- The checksum algorithm and role-assignment module are identical on main and the CBRLOAD-free hotfix branch (blob `87a2ffd6e7b6a429d48f1757fba8d8be44d65137`). This and Experiment C weaken a preparation-regression explanation; they do not qualify portable launch.
- Original EX game analysis and a read-only diagnostic run differentiated eligibility, player-count choice, and mutual confirmation. The passive trial sampled availability 1 on both cabinets throughout all 86 sampled cabinet-selection observations (43 per cabinet); both retained menu choice 1 and went to phase 54 when the selection timed out. In a second instrumented trial both selected choice 2 using normal gun input, advanced to phase 59 with selection flags 2, then reached phase 86 with flags 6. The latter trial recorded 8,105 receipts. Extra instrumentation was not part of the final tested relay.
- Practical input sequence: wait for both original games to boot and the native link to initialize; insert native credits on both, use the pedal to start, aim each gun at the **right-hand two-player cooperative card**, verify highlight and pull the trigger before the countdown expires. Verify both native cooperative confirmation screens, then choose Normal on both and allow original tutorial/scene progression. Do not treat a timed-out menu, the warning alone, a packet receipt, or mode 3 as a gameplay failure/success oracle. Screen coordinates and input delays depend on calibration, display and emulation speed. The successful headless test used ordinary pointer movement, 1.2 s aim settling, a 0.4 s trigger hold and release; these are research harness timings, not mandatory player actions.

## Exact main-relay live retest

The subsequent unmodified main research relay was run with the explicit EX opt-in `COBRA_EXPERIMENT_PHASE89_BARRIER=1` and a 180-second bound. The private scalar trace and separately regenerated existing audit agree.

| Observation | Result |
|---|---|
| Original phase-89 hold | 87.116638 s |
| Both original source announcements released | 87.122387 s |
| Source counters at release | 5612 / 5611 |
| Native publication events | 17,459 |
| Native receipt events | 17,431 |
| Expired observations | 26 |
| Native phase diagnostic samples | 358 |
| Sampled active transport state bases 0x600 / 0x700 | 916 per cabinet |
| Observed stuck phase-89 handoff samples | 0 |
| Bounded summary | present, no relay stop error |

Both original screens showed separate active Story 1 casino views and HUDs. Native receipt events and sampled transport states alone do not establish frame lockstep or remote damage equivalence. No forced eligibility, menu selection or gameplay phase writes were used; this is the existing experimental game-layer relay, not a hardware i.LINK emulator.

## Verification and limits

- Re-executed the 28 focused continuous relay, session, packet and handoff audit tests: all passed. Re-generated the sanitized handoff audit from the retained private trace and byte-compared the output: exact match.
- Full available local repository ZIP snapshot: 835 tests discovered, 820 passed, 15 skipped, zero failures. Not a freshly cloned full current-main suite or native Windows CI result.
- The final test completed its bounded relay duration. Earlier interrupted attempts required SIGTERM; issue [#25](https://github.com/sector-c/pine-link/issues/25) remains open. An earlier stale-process restart caused an OOM; do not generalize final bounded completion to arbitrary shutdown.
- Mid-game decline-Continue, surviving-player progression and new-credit rejoin remain **untested**, issue [#29](https://github.com/sector-c/pine-link/issues/29). Keep this issue open; this retest is a prerequisite only.
- [PR #22](https://github.com/sector-c/pine-link/pull/22) and [PR #27](https://github.com/sector-c/pine-link/pull/27) still require their native managed Windows gates; JP and broader fault paths are not qualified here. Preserve the EX-only experimental opt-in.
- Raw original game payloads, dongles, SRAM, binaries, screenshots and private paths are not included in this report. The sanitized scalar findings are sufficient to document the observed result.

Prior longer gameplay evidence remains in [Area 1 to Area 2 qualification](cobra-ex-area1-to-area2-qualification-2026-11-29.md). See also [phase-89 handoff research](../docs/games/cobra/cobra-phase89-handoff-research.md).
