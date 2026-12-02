# GT3 PINE-only multiplayer qualification

**Current entry point:** GT3 is now an opt-in configuration of the
ordinary `python pine_link.py` application. The older standalone
`--gt3-managed` launcher and its experimental key-rewrite mode have
been removed. All live game communication uses the **original GT3 ISO,
stock PCSX2 and a native EE adapter installed through PINE**, with no
replacement IRX or HostFS requirement.

See **[GT3 normal startup](gt3-normal-startup.md)** for exact
`pine_link.ini` configuration and the safe launch, pause, stage,
connect, resume and shutdown workflow.

## Tested configuration

- Linux with stock PCSX2 2.9.129; Windows GT3 lifecycle remains unqualified.
- Original US GT3 v1.10 (`PBPX-95503`, CRC `8AA991B0`).
- Two independent, explicitly disposable PCSX2 game profiles with PINE
  enabled and separate private runtime/socket directories.
- Both guests paused at the verified original initialized pre-i.LINK
  boundary for 14-hook resident EE adapter installation.
- Raw/unmodified original PFIM session keys; no experimental
  coalescing or periodic refresh.

Three independent original two-console sessions previously reached
Compete and the Super Speedway race path without a replacement IRX.
The raw-key trial exchanged 2,615/2,616 original PFIS requests and
completions without reported failures and verified process-lifetime
cleanup using original owned `Popen` handles. Those trials preceded
this normal-entrypoint routing work.

## Remaining validation

A full two-lap results-screen comparison, verified synchronized remote
vehicle positions, save-state/reset/hot-uninstall, Windows support, and
installation into a guest PiNE.LINK did not launch or own remain
**unqualified**. Normal startup does not silently assume these
capabilities: it requires explicit `enabled=true` and
`disposable=true` in the configuration and an operator-controlled VM
pause before any guest memory write.

Historical work, including the old DA09 HostFS/IRX reference and
earlier first-PFIM topology hypotheses, is retained in `research/`
and archived reports for reproducibility. It is not another user-facing
connection method and is not installed into the original game.
