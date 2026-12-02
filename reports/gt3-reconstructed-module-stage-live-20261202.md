# GT3 reconstructed no-pause: importable staging module live qualification (2026-12-02)

**Passed:** actual research `experimental_permanent_gate_stage.stage_cohort()` staged and armed two fresh owned GT3 USA v1.10 stock PCSX2 instances without manual pause; the recovered `AutoReservedHost` attached and sustained original PFIM traffic.

**Not passed:** a second PFIS run using this module, completed race/results screen, repeat race, fully automated startup, graceful shutdown, or main/production qualification.

## Why this separate test matters

The immediately preceding full Super Speedway run demonstrated **8,507/8,507** native RPCs including **5,053/5,053** original PFIS frame completions with no PFIS error replies, but its runner included the staging procedure inline and used temporary import compatibility shims for missing modules. Since then the research branch has gained full importable reconstructed implementations of the guest package, CORE gate, staging module and recovered native host.

This independent test used those actual checked-in modules, with no fake module replacements:

- `research.gt3.experimental_permanent_gate_stage.stage_cohort`: Git blob `2900d31b3e7b70864d2e32647aeeaac6afe47a4b`.
- `research.gt3.automatic_guest_hook_transaction.build`: Git blob `e9db6b0c4d3e780940302d052cb8add771feeebd`.
- `research.gt3.auto_reserved_host.AutoReservedHost`: Git blob `0179bbf6d23370b098188e0f53b4c6d8d7e08973`.

The original guest ISO, BIOS and emulator are private user-provided inputs; none are committed.

## Live observations

- Two entirely fresh owned, disposable Linux/Xvfb stock PCSX2 guests; original identity and Unix PINE process ownership read from the live emulator. Same isolated research-only cold-boot gate pnach, not the normal PiNE.LINK launcher. No pause commands.
- At **t=70.30s**, `stage_cohort` returned `staged=2, armed=2, states=[0,0]`, with payload SHA-256 `d8b4d43029b11f30d64aa49b0f309344aa0c988ad45fb9ab503aced00e79baee`. The module read back staged code and original instruction inventories before exposing either readiness pointer. The test runner issued no original instruction-site PINE writes.
- At **t=70.31s**, host attached with `state=active`, `preinstalled_peers=0`, `cohort_size=2`, before i.LINK selection.
- At **t=87s**, both guest statuses were `2` and both native workers ready. Two subsequent i.LINK entries reached complementary **Console ID 2 / Console ID 1** settings screens. Selecting Compete reached **Super Speedway** and Class C/Altezza setup on one console; the other showed Waiting.
- Final **t=244.65s**: both statuses `[2,2]`, both native workers ready, **1,833/1,833** original PFIM requests/completions, 1,836 published callbacks. Per-peer PFIM: **660/1,173**, PFIS: **0/0**, zero PFIS error/future/cancelled replies, no recorded host fault.
- The bounded test ended during car setup, **before** PFIS started. Neither car finished a lap and no results screen was observed. At t=254.80s both owned processes were disposed with exit codes `[-9,-9]`, requiring force termination rather than graceful exit.

## Evidence and checks

- `gt3-reconstructed-module-staging-live-20261202.zip` SHA-256 `c26eb1a58f9fe77f1c49614c81a9aa6b13bdf1e8e34e6b2a8c5d8f6ae1255ce8`. Contains an exact local runner snapshot (SHA-256 `f253e14b07c4b62cd6a41bf99c2fc0e3ae4e7b3b42306bb5c3541109ba008e78`), event trace (SHA-256 `09278b2a048af69b31ae33eb70954dc2d96837f4969eeabc64cfa9bcb3ce556f`), final counters, GUI screenshots and emulator logs. Excludes copyrighted media and emulator binaries.
- Focused Python module tests `tests.test_gt3_experimental_permanent_gate_stage`, `tests.test_gt3_reconstructed_live_package`, and `tests.test_gt3_auto_reserved_host`: **23 passed**.
- This was a separate fresh live session from the longer full-PFIS run. Do not combine the 1,833 PFIM-only counters with the preceding 8,507 total as if both came from one run.

## Integration gates

The reconstructed importable staging and host contract now have positive live admission evidence. The remaining blocking gates are: reproduce the PFIS milestone with the importable staging path; fully owner-managed configuration, boot patch isolation, input coordination and teardown; independent safety tests for faults during staging/arming/guest installation; results and repeat-race qualification; and an explicit opt-in path before any default replacement of the working pause-gated relay. Keep PR #81 draft and `main` unchanged for the no-pause activation.
