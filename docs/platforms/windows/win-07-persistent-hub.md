# WIN-07 persistent Windows hub (candidate)

Baseline main 65e7c45ce703bb6714cccc7f9e6629a6be03982d. WIN-03 through WIN-06
are ancestors of this baseline. No CI workflow added, no managed writable
Windows admission enabled, and no guest content patches introduced.

## Candidate implementation

- Ordinary Windows --hub obtains corroborated full process-generation
  observations from the local TCP table; external processes are never owned.
- Strict owned discovery uses the WIN-04 listener/established-peer adapter.
  Loss of ownership during identification discards the observation.
- Existing shared hub token, epoch, arbitration, reset, grace, lease and
  quarantine logic remains in charge; there is no Windows-specific game engine.
- Native console handler requests owner-thread shutdown for console close;
  Ctrl+C and Ctrl+Break use Python signal handlers. The close callback waits
  at most four seconds. Windows can terminate the process before cleanup
  completes, especially during startup or a slow native operation. The WIN-06
  dirty marker remains the recovery gate after an interrupted owned run.
- Windows key polling is bounded and remembers split extended-key sequences.
- Persistent named cabinet groups gain an explicit read-only --hub mode.
  A single hub owns the PINE connections; it stays alive after a cabinet exits.
  R requests protocol reset, 1-8 explicitly restart the corresponding
  exited/stopped cabinet only when the hub observes it offline and safe,
  Q/Ctrl+C shuts down. Restart does not recreate cabinet profiles. The hub
  closes before the cohort, which closes jobs before releasing profile locks.
  Any restart exception aborts the run and invokes cleanup; no automatic retry.
  This mode excludes other PINE clients, unlike the ordinary WIN-06 run mode.

## Test and qualification

From repository root:

    python -m unittest tests.test_win07_persistent_hub -v
    python -m unittest discover -v

Linux regression on the uploaded branch snapshot plus the three tested source
corrections (Python 3.13.5): 746 collected, 732 passed, 14 native Windows
skipped, zero failures. All 12 WIN-07 focused tests passed; the bounded Linux
hub CLI smoke test also exited normally. The initial full run caught an old
WIN-04 PID-only mock incompatible with full-generation snapshots; corrected
without relaxing the observation-only admission assertion. The three added
shared lifecycle tests exercise exact revision/grace, clean lease release and
fresh admission, and cleanup-failure quarantine using synthetic clients only.
Native Windows execution remains outstanding.

With a previously initialized or registered independent cabinet group:

    python tools/windows_cabinets.py run --parent PATH --name GROUP --hub

Use the existing WIN-06 setup and recovery instructions. Registered existing
profiles retain fixed PINE slots; no new game or configuration patches.
For generated groups the existing WIN-06 port policy remains unchanged.

Native test procedure: start the group; confirm both slots detect the exact
game revision with distinct owned process generations. Close one cabinet;
confirm the hub and survivor remain active, the closed slot becomes offline,
and its old token is invalidated. Press its slot number to relaunch; confirm
fresh process/connection generation and unchanged survivor. Exercise R, Q,
Ctrl+C, Ctrl+Break and actual console-window closure. Confirm clean exits
release locks and retain cabinet data; interrupted exits retain the run
marker. Repeat with each supported emulator and multiple game revisions.
Capture event output, emulator/Python/Windows versions and marker state.

## Outstanding

- Native Windows regression and console/PCSX2/PCSX2X6 qualification.
- Actual writable Windows session lease admission/release, cleanup quarantine
  and mixed-protocol switching: both Windows backends are still observation-only.
  The synthetic shared lifecycle tests are not proof of native managed writes.
- Game-specific managed launch/attachment including GT3 and Cobra must not
  be enabled merely because observation/restart works.
- WIN-07 completion criteria are not yet satisfied; native qualification is
  required before marking Windows and Linux behavior equivalent.
