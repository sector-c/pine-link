# GT3 native-allocator test route

This is an **explicit Linux test candidate**, not a production-qualified
replacement yet. It imports the PR #81 fileless native cohort, uses fresh
owned disposable stock PCSX2 2.9.129 instances, and does not require
manually pausing the VM, an external pnach, or a modified ISO. It does
not change ordinary GT3, Cobra, or card-reader startup unless explicitly selected.

## Requirements

- Linux, Python 3.10+, stock PCSX2 2.9.129, original GT3 USA v1.10 ISO.
- clang, ld.lld and llvm-objcopy (for example Debian/Ubuntu packages
  `clang lld llvm`).
- Two independent disposable PCSX2 data profiles, with initialized
  `inis/PCSX2.ini`, PINE enabled, distinct PINESlot values, compatibility
  patches, cheats and widescreen patches explicitly disabled; no external
  pnach in either profile. Do not use your everyday profiles.
- Close any existing emulators using those profiles. Use the actual
  executable, not a wrapper that forks to an unrelated PID.

Use the normal command line with the explicit test adapter:

```sh
python pine_link.py --gt3 --adapter native-allocator-test \
  --pcsx2 /path/to/pcsx2 --iso /path/to/GT3.iso \
  --profiles /path/to/profileA /path/to/profileB --disposable --auto-start
```

Or configure `[PiNE.GT3]` in `pine_link.ini`:

```ini
enabled = true
disposable = true
adapter = native-allocator-test
auto_start = true
pcsx2 = /path/to/pcsx2
iso = /path/to/GT3.iso
profile_1 = /path/to/profileA
profile_2 = /path/to/profileB
```

Then run `python pine_link.py` from an interactive terminal.

## Test procedure

1. The launcher verifies the original ISO, builds the candidate gate, then
   starts the two separate PCSX2 processes.
2. Navigate both to Arcade Mode and highlight I.LINK Battle. Do not select
   it. Type `ready` in the terminal. Leave both controllers idle while
   staging. Only the operator may control the two test windows.
3. When prompted, select I.LINK Battle once on both consoles. Wait for
   both native allocations. Return both to the Arcade I.LINK highlight
   if necessary, and type `ready`. Leave both controllers idle during
   package upload and host arm.
4. When prompted, select I.LINK Battle again on both consoles. Wait for
   `GT3 NATIVE READY`. Enter I.LINK again if the game returns to Arcade.
5. In i.LINK Settings select **Compete**, not Broadcast, on both consoles
   within the original game's join window. Set distinct Console IDs.
   Select the track and cars in the original UI. Observe both player HUDs,
   race results, menu return, and a repeat race.
6. Ctrl+C disposes the owned emulator processes. The program reports
   their actual exit codes; this is not a guarantee of graceful shutdown.

The launcher performs native allocation/staging and relay setup itself;
menu confirmation remains deliberately operator-guided. It does not
drive, navigate, pause or modify unrelated emulator instances. Do not use
save states or reset during this test. No hot detach or fallback occurs on
failure. Start fresh disposable processes for another attempt.

## Status

The imported runtime is the PR #81 research implementation. Previous
experiments showed linked Super Speedway traffic and one completed lead
race plus same-process re-entry. The new launcher is **not yet live-tested**.
Independent second-console results, a completed repeat race, cache/padding
ownership, Windows, more than two players and graceful instrumented
shutdown are not qualified by this integration. The old paused route is
deprecated but remains available with `adapter = legacy-paused`.
