# GT3 PINE-only: second original two-console race reproduction

**Date:** December 1, 2026. **Status:** second independent original-game
race-entry and sustained two-way PINE EE-resident PFIS verified. No results
screen or generic lifecycle safety qualification.

## Exact setup

- Restored the user-supplied original GT3 USA v1.10 ISO from seven archive
  segments and restored user-supplied stock PCSX2 v2.9.129 AppImage and BIOS.
- Two fresh PCSX2 processes in independent private Linux profiles, two
  independent X displays and private PINE Unix sockets. Game executable CRC
  `8AA991B0` on each guest.
- `HostFs=false`, user `EnablePatches=false`, `EnablePINE=true`.
  No DA09 replacement `PDI1394.IRX` or data-only loader redirect.
- Each paused guest passed PINE exact original signatures/initialized
  pre-i.LINK state. The existing source-managed installer installed the
  14-hook native EE adapter into a validated 32 KiB native-owned arena
  **using PINE alone**, without modifying any on-disk game image.
- **This second test used the supplied older source ZIP's no-IRX managed
  implementation, not the exact final PR #77 checkout.** Existing opt-in
  `coalesce_observed_key=True`/`key_refresh_seconds=1.0` policy was active.

## Real game observations

1. Both retail GT3 instances booted and entered Arcade -> i.LINK Battle.
   The original console settings screens displayed different IDs **1 and 2**.
   The native EE host had completed real PFIM requests and the workers'
   heartbeats were advancing on both consoles.
2. Both selected the original **Compete** option. Console ID 1 controlled
   Super Speedway / Class C / Altezza RS200 / automatic transmission /
   Racing. The other guest waited for peer selections. Both proceeded
   through original race loading.
3. Both consoles rendered Super Speedway. Console B showed the original
   **Lap 1/2 HUD and advancing lap timer**, and accelerated from 0 to
   **32 mph** through ordinary game input. Console A rendered the original
   synchronized track camera, although its independent race HUD and
   remote-car position were not verified.
4. At a preserved successful host checkpoint, the two original EE
   adapters had processed **2,864 / 2,863 PFIS requests and completions**
   respectively. Every request had a corresponding completion; there
   were **zero PFIS failure or future-frame replies**, with both original
   native EE workers ready and no host-side transport fault reported.
5. **Neither 2-lap race results screen was reached.** Successful
   race-frame transport is not full game lifecycle qualification.

## Regression and cleanup evidence

The supplied previous source checkout's focused
`test_gt3_mailbox_host`, `test_gt3_full_resident_host`,
`test_gt3_late_worker`, `test_gt3_relay_faults` tests completed:
**30 passed**. PR #77's exact integration branch CI remains unverified.

For this experiment, a temporary harness reattached to the specific two
child PIDs it had just launched using `psutil.Process`, rather than
retaining the original `subprocess.Popen` handles. On shutdown, the
harness's `psutil.TimeoutExpired` escaped the managed supervisor's
expected `subprocess.TimeoutExpired` catch. A later independent process
inspection confirmed **both emulator PIDs and the host PID had exited**.
However, the supervisor's final verified host-close call was not executed,
so **this is NOT a clean lifecycle/disposal test**. The standard launcher
still uses original Popen handles and was not exercised in this teardown.

The ZIP evidence is named
`gt3-pine-only-second-live-race-evidence.zip`, SHA-256
`05208812dc3394e24760927a1b7f420cd6467248642703fa1425581200233f21`.
It includes the full original host telemetry, final status snapshot,
operator-input screenshots and a local test log, without copyrighted ISO,
BIOS, emulator binaries or replacement IRX.

## Integration implication

The original multiplayer race was independently reproduced on PINE-only
EE code, but this test is **not** proof of the exact PR #77 source,
Windows portability, guest reset/save-state/hot-detach, autonomous
admission or both results screens. Continue integrating verified
host-side reliability and read-only hub diagnostics, while keeping
production automatic GT3 writes disabled until those gates pass.
