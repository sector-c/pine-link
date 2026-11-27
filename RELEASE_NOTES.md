# PiNE.LINK v0.3.1 — TC3 public testing snapshot (2026-11-27)

Experimental source distribution for Python 3.10+ and stock PCSX2. This snapshot is intended for functional multiplayer testing, not a claim of hardware-accurate i.LINK emulation.

## Included
- US Time Crisis 3 (SLUS-20645 / 7290669C / 1.00) and experimental Japanese Time Crisis 3 (SLPS-25290 / 7281FD94 / 1.00).
- Shared two-console EE relay, verified virtual node binding and restoration, strict runtime protocol discovery.
- Japanese regional comparison and regression tests. Optional research diagnostics remain deferred.

## Windows quick test
1. Extract the entire ZIP to a folder. Install Python 3.10 or newer if needed. No pip dependencies.
2. Start two independent PCSX2 instances with separate configuration directories and distinct PINE slots 28011 and 28012. Enable PINE on both. Use the same supported retail revision on both consoles; do not mix US and JP.
3. Open PowerShell in the extracted folder (the one containing pine_link.py).
4. Run `python pine_link.py --list-protocols` (or use `py -3` in place of `python`). Expect two valid profiles.
5. Run `python pine_link.py 28011 28012`. Navigate both games to Arcade mode. Wait for LINK to become selectable, select LINK on both, then select Story Mode on the first console.
6. Stop PiNE.LINK with Ctrl+C before closing, resetting, switching games or loading save states in either emulator. Restart both VMs if restoration cannot be confirmed.

## Testing targets
Check LINK discovery, synchronized gameplay, scoring and continues, area/stage transitions, completion and clean disconnection. Record the PCSX2 version, game serial/CRC, observed problem, area and console output. To retain the existing console output on Windows, PowerShell supports `python -u pine_link.py 28011 28012 2>&1 | Tee-Object -FilePath tc3-session.log`. This is shell logging, not a new PiNE.LINK option.

## Evidence and limitations
- US earlier relay: cooperative combat and assisted area transition; current build has not been requalified in extended US gameplay.
- JP: live packet and node assignment verification; 35-second Linux two-console relay test, 3487 published groups, both reached readiness 3 and LINK became selectable; linked combat and transitions not yet qualified. See [comparison report](reports/tc3-japan-comparison.md).
- Snapshot check: both protocol profiles listed successfully and all three Japanese profile regression tests passed using source files checked against repository blob hashes; the full existing suite was not rerun for this packaging change.
- Windows live transport, full campaign, cross-region sessions, and SLPS-25289 bundle revision remain unqualified. Do not expose PINE to a network. Packet sampling races and repeated samples remain possible.
- No game assets, game binaries, BIOS, emulator, Python runtime or proprietary packet dumps included.

No changes to relay behavior in this packaging commit.
