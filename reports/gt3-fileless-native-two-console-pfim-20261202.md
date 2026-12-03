# GT3 fileless native-allocator dual-console guest install + PFIM (2026-12-02)

**LIVE MILESTONE PASSED:** Two independently owned, stock PCSX2 2.9.129 instances booted an untouched original GT3 USA v1.10 ISO, with **no .pnach, no emulator pause**, and executed GT3's own `memalign(64,32768)` from an i.LINK-menu PINE-only RAM bootstrap. Each guest then executed the relocated native 13-hook transaction in its own allocator-owned EE block and exchanged **4/4 original PFIM requests/completions** through the PINE relay.

**NOT PASSED:** sustained PFIM, original PFIS race traffic, two controllable race HUDs, completed laps/results, aborted-race reentry, graceful shutdown, and production/main integration for this **fileless dynamic** approach. Do not combine these counters with PR #81's separate pre-heap, boot-patch route, whose PFIS traffic has already been shown.

## Exact successful live sequence

Source/runner: `run_fileless_dual_live_v3.py`, linked to [`fileless_late_gate_v3.py`](../research/gt3/fileless_late_gate_v3.py), [`fileless_dynamic_guest.py`](../research/gt3/fileless_dynamic_guest.py), [`fileless_dynamic_cohort.py`](../research/gt3/fileless_dynamic_cohort.py), and [`arcade_ilink_visual_guard.py`](../research/gt3/arcade_ilink_visual_guard.py). The **four-span v3 gate** repairs the original `runILink` argument / stack / RA ABI while retaining separate native-allocation and arm pointers; it supersedes the earlier gate that did not restore the second original argument.

- Fresh original PCSX2 PID 30137 / 30188, separate locally owned PINE sockets, isolated disposable profiles. Both recorded `patch_files=0`, original global allocator base `0x004B2C10`, original heap start `0x004B2C0C`, and stable initialized original link drivers.
- t=18.645s: both guest CORE gates staged by PINE, **unarmed**, after boot with no original user .pnach.
- Original Arcade i.LINK Battle visually recognized at row 6 on **both** guests before first Cross; no blind menu bursting.
- t=101.259s: first i.LINK selection yielded native **`0x01D205C0`** in each guest's *separate* virtual EE address space. Both ready pointers still zero. Earlier research independently audited the block's native allocator ownership.
- t=101.784s: each instance uploaded/read back an independently relocated **2,468-byte** native EE adapter + 13-site guest transaction, SHA-256 **`66838b5a0686d70bb29f9f27e0e7e44dfed0d5d87cc425f4aa0007287551dc53`**.
- t=101.894s: the host attached with **2 peers / 0 preinstalled**; only at t=101.902s were both readiness pointers armed. No host original-instruction-site installation.
- The second i.LINK choice was **visually verified** for both guests at row 6 before Cross. At t=106.379s the guest installer status pair was `[2,2]`; host inventory verification accepted all 13 replacement words in each guest. Both native workers ready by t=106.935s.
- Final t=121.610s: 737 host polls, **4 submitted / 4 completed** original RPCs, all PFIM (**2 per console**), **10 callback publications**, two ready workers, topology generation 2, **zero PFIS**. No host fault in trace. No claim that 4 PFIM packets establish Compete negotiation or a race.
- t=131.841s: both exact owned PCSX2 processes disposed with exit codes **[-9,-9]**, meaning SIGKILL after the shutdown window; *not* a graceful emulator exit.

## Independently verified local checks

Using the **original privately extracted decoded CORE** (SHA-256 `e7a00af1e924711e2441c9c0c00ad3a1f4b3f8b251cafac644a94d059abf3645`):

```sh
GT3_ORIGINAL_CORE_DECODED=/path/to/private/core.decoded python -m unittest \
  tests.test_gt3_fileless_dynamic_guest \
  tests.test_gt3_fileless_dynamic_cohort \
  tests.test_gt3_fileless_late_gate_v2 \
  tests.test_gt3_fileless_late_gate_v3 \
  tests.test_gt3_pine_serialization \
  tests.test_gt3_arcade_ilink_visual_guard \
  tests.test_gt3_arcade_menu_observer \
  tests.test_gt3_late_allocator_relocation \
  tests.test_gt3_automatic_transaction_candidate -v
```

**57 tests passed, no skips or errors.** The updated v3 tests validate actual compiled four-span instructions, two separate pointers, preserved a1 / SP / RA, stock fallback and exact original-media cave admission. Original test code had referenced an obsolete `RESUME_GATE` symbol from a superseded v3 design; it was corrected and rerun.

## Evidence package

`gt3-pr81-fileless-native-two-console-pfim-verified-20261202.zip`: SHA-256 `07d7e3428c85206defb7b5117eda6650b15144e5749e5f9035a4f09aa28d9151`, 1,890,298 bytes. Contains exact runner + source snapshots + corrected tests + 57-test log + two owned-emulator logs + real i.LINK-selection screenshots + complete trace + per-file digest manifest. Live trace SHA-256 `a40c31306a1b9db2f66991c717b19f9da97b0896fc80aebac418bf6df450fc79`. Runner SHA-256 `adce71e6cd555d38dce8db66d25609a0d27e3eb97131ddf0ec875211416fed95`. The full archive is supplied as a conversation artifact, not a repository blob. No original GT3 ISO, BIOS, emulator binary, save data or private emulator profiles are included.

## Remaining integration blockers

1. Complete genuine original PFIM discovery / Compete UI using **the fileless dynamic cohort** without accidentally re-entering stock Single Race. Require visually grounded settings and topology progression.
2. Enter two-console GT3 Super Speedway and verify original PFIS requests/completions and both original HUDs; then separately qualify completed race/results and same-cohort reentry.
3. Harden and prove always-valid execution of the injected CORE scratch spans, EE recompiler coherency, save-state/reset fault handling, and state restoration before considering production. The after-return CORE padding spans were verified statically and worked in this bounded run but are **not formally allocated executable storage**.
4. Replace hardcoded research-only Linux/Xvfb runner with a portable, owner-managed, explicitly opt-in launcher; avoid user game copies and require no external boot patch. Test abnormal shutdown and never hot-free/hot-detach a hooked guest.
5. Preserve the working main pause-gated route and PR #81's separately proved pre-heap-gate no-pause experimental route until fileless production graduation.

All source/evidence changes are on research PR #81. Main is unchanged. This report is historical test evidence, not permission to switch the default.
