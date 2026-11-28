# WIN-05 Windows emulator supervision (candidate)

This extends the existing observation-only qualification cohort. WindowsBackend.launch,
managed launch capabilities and writable relay admission remain disabled pending native
Windows and live emulator qualification. No GitHub Actions workflow is added.

- Explicit executable or unambiguous recognized executable in a supplied local installation.
  Directory discovery is name-based, not binary identification. An explicit executable is
  trusted by the operator. Existing PCSX2/PCSX2X6 argument preflight is preserved.
- Native Unicode argv and optional per-profile Unicode environment overrides. Child
  environment inherits the parent plus case-insensitive overrides; it is not a sandbox.
- Creation-time private kill-on-close Job Object, original process handle retained.
  Best-effort WM_CLOSE to visible root windows followed by bounded private-job termination
  and zero-active-member confirmation. No arbitrary process termination.
- wait_ready(port) requires original root generation, loopback listener and established
  peer evidence. It does not send PINE commands or establish guest readiness. A socket
  connection attempt uses the remaining polling deadline (native TCP transport).
- instance_status() reports root exit; stop_instance/restart_instance require explicit
  session detachment confirmation. They retain profile locks, fail closed on uncertain
  cleanup, and never restart another cabinet. Restart requires fresh peer verification.
  Lifecycle calls must be serialized by the caller. No automatic relay reattachment.
- Kill-on-close covers supervisor process death under normal OS handle disposal, but
  post-crash lock-release ordering and orphan recovery are not yet qualified. Do not
  reuse a profile after supervisor crash until its previous tree is confirmed gone.

Test: python -m unittest tests.test_win05_supervision tests.test_windows_job
tests.test_windows_cohort tests.test_windows_launch (one command on one line).
Linux regression on the uploaded WIN-05 branch snapshot, including the readiness
context-manager and test-clock corrections: 680 collected, 669 passed, 11 native
Windows tests skipped. Focused suite: 38 collected, 34 passed, 4 skipped.
Native Windows and live emulator qualification remain pending.

The existing `tools/win02_qualify.py` command accepts an explicit emulator installation
folder and `--exercise-restart` with `--launch --confirm-disposable-profiles`. The exercise
requires all original peers to become ready, restarts only the first cabinet, then confirms
a new generation for that cabinet and unchanged generations for the other cabinets. This
is a local diagnostic, not a relay or gameplay test.

Native synthetic tests cover Unicode argv/environment and supervisor termination with
kill-on-close. Mock tests cover graceful/forced disposal and retained handles on timeout.
