# GT3 USA 1.10 provisional community testing

**Experimental, Linux-only, two to eight local nodes (two-console managed live evidence).** This is not a stable release or physical PS2 hardware bridge. Use an owned original GT3 USA v1.10 ISO (PBPX-95503 / 8AA991B0 / 1.10), stock PCSX2 (2.9.129 tested), Python 3.10+, clang and lld, and two to eight independent disposable PCSX2 data directories. No game, firmware or emulator binary is supplied.

## Prepare

- Configure each disposable profile in PCSX2 before testing: own BIOS, local PINE enabled with distinct slots, original game compatibility patches disabled, separate memory cards/settings, separate controller mappings as needed. Do not reuse valuable saves or active emulator sessions, or allow shared/symlinked data paths.
- Close all emulators and any other PINE tools. Keep PINE local only.
- From the repository root, check `python pine_link.py --list-protocols`. The GT3 USA v1.10 entry must report `gt3-managed-v1`. The ordinary relay command will not attach to GT3.

## Launch

```sh
python pine_link.py --gt3-managed --pcsx2 /path/to/pcsx2 \
  --iso /path/to/owned-GT3-USA-1.10.iso \
  --profiles /path/to/disposable-profile-A /path/to/disposable-profile-B \
  --disposable
```

Use the executable and data-directory roots accepted by your PCSX2 installation. The wrapper accepts 2–8 distinct profile paths and launches every process using private local runtime/socket directories. Wait until all games have initialized at the title screen or Arcade menu, before entering i.LINK Battle. Pause all using PCSX2's emulator pause control (not the game's pause menu); press Enter in the launcher only after all are paused. If validation refuses, let the launcher close all processes, and retry from fresh boots. Never resume during installation. When the launcher reports installation successful, resume all VMs. Enter Arcade > i.LINK Battle on every node.

Select Compete on all intended racing consoles before confirming any choice. GT3 has historical evidence for up to six racers as a target, not eight racers. Treat extra nodes as experimental Broadcast candidates. Alternatively, select Compete and Broadcast to test the spectator view. Follow the original game menus for course, class and car. For the first trial use Super Speedway, Class C and automatic transmission. Do not reset, change games, load states or disconnect the relay during the session. Exit with Ctrl+C in the launcher; it must terminate all owned emulators before host detachment and may forcibly terminate them. No runtime hot-unload is supported. All selected nodes must remain present; a departed or faulted VM ends the managed session. Reentry with unchanged membership does not require a launcher restart. Adding or removing a VM requires a fresh managed session. See [persistent hub roadmap](gt3-persistent-hub.md).

## What to test and report

- PCSX2 version, OS, exact PINE identity, CPU/GPU, profile configuration and terminal log (do not include BIOS, ISO, personal paths or saves).
- Whether both native console IDs appear, Compete/Compete selection works, race starts, independent controller input moves each driver, both views show the same positions/laps, and results agree after a full finish.
- Test a second race, return to Arcade, reenter i.LINK, then test launcher shutdown and a fresh launch. Report hangs, divergence, crashes, forced termination and any failed/future/cancelled frame replies.
- The new public CLI wrapper is provisional and has not undergone live end-to-end qualification; the underlying committed installer and host have previously reached real Compete/Broadcast driving and a subsequent Compete/Compete grid. The earlier private harness demonstrated two-driver movement. Full-race results, collision synchronization, graceful shutdown, Windows, LAN and more than two managed consoles are not yet qualified.

See [managed race-start evidence](../reports/gt3-managed-race-start-live.md), [installer evidence](../reports/gt3-managed-installer-live-28112-28113.md) and [earlier Compete/Compete evidence](../reports/gt3-stock-compete-compete-live.md). Do not distribute modified game binaries.
