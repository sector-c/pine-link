# GT3 USA 1.10 provisional community testing

**Experimental, Linux-only, two to eight local nodes (two-console managed live evidence).** This is not a stable release or physical PS2 hardware bridge. Use an owned original GT3 USA v1.10 ISO (PBPX-95503 / 8AA991B0 / 1.10), stock PCSX2 (2.9.129 tested), Python 3.10+, clang and lld, and two to eight independent disposable PCSX2 data directories. No game, firmware or emulator binary is supplied.

## Prepare

- Configure each disposable profile in PCSX2 before testing: own BIOS, local PINE enabled with distinct slots, original game compatibility patches disabled, separate memory cards/settings, separate controller mappings as needed. Do not reuse valuable saves or active emulator sessions, or allow shared/symlinked data paths.
- Close all emulators and any other PINE tools. Keep PINE local only.
- From the repository root, check `python pine_link.py --list-protocols`. The GT3 USA v1.10 entry must report `gt3-managed-v1`. The ordinary relay command will not attach to GT3.

## Launch

```sh
python pine_link.py --gt3-managed --pcsx2 ./emulators/pcsx2/AppRun \
  --iso ./games/GT3-USA-1.10.iso \
  --profiles ./profiles/gt3-a ./profiles/gt3-b \
  --disposable
```

Run from the repository root for these example relative paths, substituting your actual executable, owned ISO and separately prepared disposable profiles. Explicit relative CLI paths resolve from the working directory, not the script directory. Absolute paths remain valid, including media on a separate drive. Keep the relative layout intact when moving the installation. The ordinary INI path rules and Cabinet Manager schema-2 portability are described in the [README](../README.md#portable-installation-paths) and [Cabinet Manager portability guide](cabinet-manager-portability.md); the optional experimental [GT3 cabinet group](cabinet-manager-storage-and-gt3.md) can now be supplied with `--cabinet-group`, while Windows managed launch remains unsupported.

Use the executable and data-directory roots accepted by your PCSX2 installation. The wrapper accepts 2–8 distinct profile paths and launches every process using private local runtime/socket directories. Wait until all games have initialized at the title screen or Arcade menu, before entering i.LINK Battle. Pause all using PCSX2's emulator pause control (not the game's pause menu); press Enter in the launcher only after all are paused. If validation refuses, let the launcher close all processes, and retry from fresh boots. Never resume during installation. When the launcher reports installation successful, resume all VMs. Enter Arcade > i.LINK Battle on every node.

Select Compete on all intended racing consoles before confirming any choice. GT3 has historical evidence for up to six racers as a target, not eight racers. Treat extra nodes as experimental Broadcast candidates. Alternatively, select Compete and Broadcast to test the spectator view. Follow the original game menus for course, class and car. For the first trial use Super Speedway, Class C and automatic transmission. Do not reset, change games, load states or disconnect the relay during the session. Exit with Ctrl+C in the launcher; it must terminate all owned emulators before host detachment and may forcibly terminate them. No runtime hot-unload is supported. All selected nodes must remain present; a departed or faulted VM ends the managed session. Reentry with unchanged membership does not require a launcher restart. Adding or removing a VM requires a fresh managed session. See [persistent hub roadmap](gt3-persistent-hub.md).

## What to test and report

- PCSX2 version, OS, exact PINE identity, CPU/GPU, profile configuration and terminal log (do not include BIOS, ISO, personal paths or saves).
- Whether both native console IDs appear, Compete/Compete selection works, race starts, independent controller input moves each driver, both views show the same positions/laps, and results agree after a full finish.
- Test a second race, return to Arcade, reenter i.LINK, then test launcher shutdown and a fresh launch. Report hangs, divergence, crashes, forced termination and any failed/future/cancelled frame replies.
- Main's direct managed launcher is provisional. The separate [P0 research branch](https://github.com/sector-c/pine-link/tree/research/gt3-p0-connection-reliability) has live two-console evidence through the persistent `--gt3-hub` launcher with the explicit `--experimental-first-pfim-topology` flag. Three candidate cold launches reached native settings first try; both driver/spectator and independently controlled two-driver gameplay were observed. Trial 3 required repeated role-confirmation inputs, so it is not a strict acceptance pass. The flag is not available on main and is disabled by default on the candidate. [Issue #15](https://github.com/sector-c/pine-link/issues/15) remains open. Full-race results, collision synchronization, live adverse timeout/reset recovery, Windows, LAN and larger racing cohorts are not yet qualified.

See [managed race-start evidence](../reports/gt3-managed-race-start-live.md), [installer evidence](../reports/gt3-managed-installer-live-28112-28113.md) and [earlier Compete/Compete evidence](../reports/gt3-stock-compete-compete-live.md). Do not distribute modified game binaries.
