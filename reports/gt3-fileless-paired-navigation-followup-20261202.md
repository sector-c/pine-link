# GT3 fileless dual-console: paired menu navigation guard (2026-12-02)

## Observed blocker

After a successful **separate** ABI-restored no-pnach two-console run with two guest installation statuses `2/2` and 4/4 original PFIM requests/completions, follow-up attempts to trigger another i.LINK selection revealed a test harness issue rather than a demonstrated guest installer regression.

One retry trace recorded two real Arcade screens at around t=58s: guest 0 row 0, guest 1 row 4 (Clear Status). The automation then navigated **guest 0 sequentially** through all seven menu rows, reaching visually confirmed row 6 at t=78.505s. Only afterwards did it look again at guest 1; by t=107.386s guest 1 was no longer visibly at Arcade. The runner **refused to send blind input**, disposed its two owned guests (reported exit codes -9/-9) and logged no new PFIM/PFIS result. A separate duplicate attempt similarly failed safe on guest 1's missing Arcade screen. Neither retry is evidence of network failure or successful second-race progression.

## Research-only fix

[`research/gt3/arcade_ilink_paired_nav.py`](../research/gt3/arcade_ilink_paired_nav.py) implements **paired round-robin menu navigation**, using the existing [screen classifier](../research/gt3/arcade_ilink_visual_guard.py). Before each bounded set of Up/Down keypresses, it requires **fresh, valid observations of both** original Arcade menus. It sends at most one navigation keypress per guest per round, requires two consecutively observed frames with **both** guests at I.LINK Battle, and returns **without pressing Cross or invoking installation**. Unknown frame, stalled menu or exhaustion fails closed. It does not launch PCSX2, patch memory, pause the emulator or control relay traffic.

[`tests/test_gt3_arcade_ilink_paired_nav.py`](../tests/test_gt3_arcade_ilink_paired_nav.py) adds 8 synthetic tests for interleaving, transient loss, stuck input, validation, no premature Cross and bounded failure. New module + existing 58 focused allocator/gate/cohort/visual/transport cases passed **66/66** locally using the private original decoded CORE (`GT3_ORIGINAL_CORE_DECODED`). Test command:

```sh
GT3_ORIGINAL_CORE_DECODED=/path/to/core.decoded python -m unittest -q \
  tests.test_gt3_arcade_ilink_paired_nav \
  tests.test_gt3_fileless_dynamic_guest \
  tests.test_gt3_fileless_dynamic_cohort \
  tests.test_gt3_fileless_late_gate_v2 \
  tests.test_gt3_fileless_late_gate_v3 \
  tests.test_gt3_pine_serialization \
  tests.test_gt3_arcade_ilink_visual_guard \
  tests.test_gt3_arcade_menu_observer \
  tests.test_gt3_late_allocator_relocation \
  tests.test_gt3_automatic_transaction_candidate
```

The paired guard has **not** yet been used in a completed new stock-PCSX2 PFIS run. It is a deterministic input policy and regression protection, not an emulated-networking proof. The next full qualification must use paired navigation before *every* input-triggered i.LINK transition, independently assert two installed guests and the **original fileless route's** PFIS traffic, and handle process shutdown without touching other owned sessions. Keep main's working pause-gated method and the separately verified boot-patch no-pause method unchanged until that qualification passes.
