# GT3 P0 issue #15 — real managed CLI first-entry qualification

Date: 2026-11-28. Linux stock PCSX2 2.9.129, original GT3 USA 1.10 ISO, genuine PS2 BIOS, two fresh disposable profiles, one private PINE socket per owned process, Xvfb :99, one actual persistent launcher instance with two GUI windows. This is **one candidate release-path cold trial**, not the final 20-run gate.

## Code entry

Actual top-level invocation: `python -u pine_link.py --gt3-hub --pcsx2 <extracted stock PCSX2 AppRun> --iso <original GT3 USA1.10 ISO> --profiles <profile1> <profile2> --disposable --experimental-first-pfim-topology`. The flag is opt-in and **default false**, threaded via `Gt3Staging.cohort_factory` -> `FreshResidentCohort` -> `FullResidentHost`. There were no monkeypatches, fake RPC messages, native menu writes or automatic reset/retry. The owner thread was the real `hub.gt3_cli.main`, with ordinary normal controller input delivered by an external X11 helper (no private owner-thread imitation). The `--gt3-managed` direct path also exposes the flag and forwards it to `ManagedGt3Installation`, but has not been live-tested in this checkpoint. Managed launch remains Linux-only.

## Live sequence and outcome

- Actual managed launcher detected two exact `('pbpx-95503','8aa991b0','1.10')` game identities. Nodes paused on Arcade; `autostage 1 CONFIRM`, `autostage 2 CONFIRM` both staged safely. `connect 1 2` transferred staging sessions 1/2 into resident session 3, reported READY TO RESUME.
- Both emulators resumed with their original PCSX2 F8 hotkey. Both selected native Arcade i.LINK Battle using ordinary x controls, staggered 0.5 seconds, **no manual retry**. Screens on both showed `i.LINK Battle Settings`, unique console IDs 1 and 2. Subsequent staggered native role selection advanced one to leader `ar/select_course`, other to valid `ar/wait_other`. The lead console chose Super Speedway, Class C, Altezza RS200, Automatic and Racing.
- Both original games reached **actual on-track multiplayer** with driver HUD on one and spectator viewpoint on the other (do not count as independent Compete/Compete). The last command `status` reported `menu=no-active-page`, `transport=frame-exchange`, `topology_generation=0`; both native workers ready. **917/917** and **918/918** PFIS requests/completions by peer, all PFIS failure/future/cancelled counters zero, `rpc_timeouts=[0,0]`. Gate metrics: `first_pfim_topology_gate=True`, `first_pfim_gate_waits=2`, `first_pfim_gate_ready=2`, `first_pfim_gate_timeouts=0`.
- Normal `quit` command exited the persistent CLI with code **0**. Both owned PCSX2 subprocesses terminated; no remaining emulator process. There is no game memory hot free. No actual normal race finish/results, post-frame reconnect or longer-duration endurance claim.

## Offline qualification

New code enables optional explicit CLI flag on both managed entrypoints, without enabling by default or relaxing owned-cohort checks. `FreshResidentCohort` and `ManagedGt3Installation` strictly reject non-boolean gate values. Added explicit constructor/flag contract tests. Full exact local source regression **705 passed, 9 skipped, 156 subtests passed**. The tested file content was compared against remote Git blob IDs when committed. This does not by itself qualify Windows, bigger cohorts or the opt-in direct `--gt3-managed` path.

Evidence archive: `GT3-P0-managed-launcher-first-entry-evidence.zip` SHA-256 `f4779c03f681408b2e8d60f3183b49137948abd8f5318522405a5a2d0a97a97a`; contains full CLI logs, input-driver logs, race screenshot and regression transcript. No proprietary game assets, PCSX2 binary or BIOS included. Exact log SHA-256: `fa358a5cd9428aa2300a16aad900eb5f2ed0e78506b9db7c8957e21bbfa07e62`. The GUI helper ran manually in this one trial, not an automated first-entry retry.

## Status

**One successful cold first entry through actual `--gt3-hub` opt-in path**, following two successful earlier isolated research trials. Track as candidate 1/20 only if subsequent consecutive cold trials use the same release acceptance rubric; no claim of statistically strong reliability. Issue #15 stays open; no main merge or default flag enable. Remaining: additional independent cold runs including reversed guest ordering and explicit Compete/Compete versus Compete/Broadcast, adverse topology status timeout/fault testing, no manual intervention through all qualifying sequences, and Windows only if claimed supported in release scope.
