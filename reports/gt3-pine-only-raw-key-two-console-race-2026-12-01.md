# Original GT3 PINE-only native multiplayer without session-key rewrites

**Date:** December 1, 2026. **Status:** original two-console Compete/race
reproduced with **raw** original PFIM keys, no custom IOP IRX, no HostFS,
no game ISO modifications. Managed, disposable-only Linux qualification.

## Setup

- Original GT3 USA v1.10, `PBPX-95503`, CRC `8AA991B0`.
- Two new independent stock PCSX2 **2.9.129** guests from the supplied
  original AppImage's extracted AppRun, with separate private display,
  game profiles and **separate XDG_RUNTIME_DIR** roots.
- `EnablePINE=true`, `HostFs=false`, user patches disabled.
- The existing managed 14-hook **EE resident PINE** adapter installed while
  both original games were paused at a verified driver-initialized,
  pre-i.LINK boundary. Native 32 KiB arena, no custom IRX.
- `ManagedGt3Installation(key_policy='raw')`: host reports
  `observed_key_coalescing=false`, `key_refresh_seconds=null` and
  `key_announcements_coalesced=0`. A speculative key refresher or
  coalescer did **not** contribute to the observed game progression.
- This was run against the supplied earlier no-IRX source checkout with
  the *raw-key argument* added locally. **It was not run against the exact
  final main-based PR #77 source blobs**, including the newer callback
  receipt bookkeeping. That exact-source qualification remains open.

## Live original game observations

1. Both guests passed original GT3 identity, 14-hook audit and native
   pre-i.LINK initialization checks; both EE adapters were installed via
   PINE alone and resumed with normal emulator controls.
2. Both original game menus advanced through Arcade > i.LINK Battle.
   Original Settings displayed Console IDs 2 and 1, respectively.
3. Both selected **Compete**. Console ID 2 displayed **Waiting...** while
   Console ID 1 selected **Super Speedway** (1.494 miles), Class C,
   Altezza RS200, automatic transmission and Racing mode.
4. Both original games entered original Super Speedway race graphics.
   Console B showed its original **Lap 1/2 race HUD**, advancing lap
   clock and speedometer, and accelerated to **32 mph** under normal
   controller Cross input. Console A drew the original Super Speedway
   scene, though its independent race HUD and synchronized remote
   opponent were not verified.
5. The final all-completed live snapshot at **479.6 seconds**
   showed Console A **2,615 genuine PFIS requests and completions** and
   Console B **2,616 genuine PFIS requests and completions**.
   Both reported zero PFIS failure replies, zero future-frame replies,
   zero cancelled replies and native workers ready. PFIM requests were
   **1,057 / 1,045** and the host had published 2,101 PFWE callbacks.
   This older checkout tracked host publication, not native callback
   consumption, so these 2,101 are **not** claimed as ACKs.
6. This experiment did **not** complete the two laps or show original
   results screens.

## Process-lifetime teardown

Unlike the earlier PID-reattachment harness, this run launched the
AppImage's authentic extracted stock `AppRun` directly and retained its
actual `subprocess.Popen` handles. The original bounded
`DisposableGt3Supervisor.dispose()` returned:

    all_guest_processes_exited: True
    host_detached_after_disposal: True
    native_arena_hot_free_performed: False

Both original PCSX2 processes exited before host detachment and no
unsafe hot-free or in-guest cleanup occurred. This qualifies
**process-lifetime teardown for this specific managed Linux harness**,
not reset, save states, live hot-detach, Windows or default hub auto-admission.

## Evidence

The ZIP `gt3-pine-raw-key-no-irx-race-evidence.zip`, SHA-256
`128485440c4445c870fdc9098027e799aab3e2060519119747c38230d0f58447`,
contains the raw live host log (including final disposal), summary JSON
and screenshots of original game settings, Compete, course selection
and active race HUD/vehicle acceleration. No ISO, BIOS or emulator
binary is included.

The available local managed/lifecycle/build regression subset passed
**66 tests**. GitHub Actions did not report a PR #77 run at this
checkpoint. No claim of all-green exact branch CI is made.

**Integration decision:** the old original session-key coalescer and
periodic refresh are no longer necessary for original two-console
race entry and sustained PFIS on the tested configuration. The
managed research launchers in PR #77 now default to **raw**, with the
earlier `observed` experiment left as an explicit fallback. Automatic
GT3 guest writes remain disabled until the exact final source is live
qualified, including safe lifecycle and complete race/results.
