# Native Windows primitives (implementation, not runtime qualification)

The Windows backend now supplies a query-only process identity (PID plus absolute Windows creation FILETIME) and exclusive file-handle locking for an already trusted profile directory. Identity is absent if the process cannot be queried or is not running. The lock denies concurrent opens and rejects final-component reparse points, non-disk files and hard links; it does not establish parent-directory trust or ACL isolation. No emulator admission, peer ownership or writable attachment is enabled by these primitives.

Validation on Linux: 534 tests collected, 531 passed, 3 Windows-only integration tests skipped. The native tests exercise identity and exit of a child process, lock contention across processes and hard-link rejection. The native tests are retained for local qualification. Native Windows results must be obtained before treating the primitives as qualified. Existing managed launch, peer identity and private permission capabilities remain false on Windows.

Remaining: endpoint ownership tied to a verified process, profile ACL and parent-path isolation, emulator-specific TCP/profile launch integration, managed process cleanup qualification, current-main regression and live emulator tests.

## Shared direct-child cleanup

Cobra's owned-pair disposal and GT3's launcher stop now call the same handle-based helper. It requests termination for all supplied children, waits with a bounded timeout, escalates on timeout and raises if any child is still live. It does not discover or kill arbitrary PIDs or manage descendant process trees. Windows Job Object / emulator-specific cleanup and lease behavior still require qualification.

Linux follow-up: 537 tests collected, 534 passed, 3 Windows-only tests skipped. Three new cleanup tests cover stop ordering, fault containment, and actual direct-child termination on the current host. Run these tests locally on native Windows as well.

## Native candidate follow-up

The new modules are deliberately outside managed admission:

- `platforms/windows_peer.py`: read-only evidence from both halves of an established IPv4 loopback socket, repeated connection and process identity checks; missing/ambiguous/changed evidence is rejected. TCP table observations are not durable ownership leases and do not authorize guest writes.
- `platforms/windows_profile.py`: create a new directory with a protected DACL for the current user and LocalSystem under an already trusted parent; refuse existing names and observed reparse parents. Native tests inspect the actual DACL and inherited child-file ACEs. Parent-path trust and existing-profile mutable assets remain unqualified.
- `platforms/windows_job.py`: create an explicitly supplied child executable in a private kill-on-close Job Object at creation time using the Windows 10+ job-list process attribute. Cleanup checks for zero active members before releasing handles. Native synthetic test includes a descendant. This is not yet the managed emulator launcher.
- `platforms/windows_launch.py`: read-only explicit data-path/argument/port preflight for stock PCSX2/PCSX2X6. Rejects duplicate or nested profiles, disabled PINE, duplicate ports, portable marker conflicts and observed external folder paths. Does not reserve ports or modify existing settings; effective data paths, SRAM/memory-card isolation and emulator-specific behavior require live qualification.

Local Linux development snapshot: 552 collected, 546 passed, 6 native Windows tests skipped. The local qualification procedure includes the new suites. No native results are claimed. Keep managed launch, peer identity and private-file-permission capabilities disabled until native and live admission contracts are verified.

API references: [TCP ownership table](https://learn.microsoft.com/en-us/windows/win32/api/iphlpapi/nf-iphlpapi-getextendedtcptable), [creation-time job assignment](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-updateprocthreadattribute), [PCSX2X6 v0.2.22 Qt launcher](https://github.com/PS2Homebrew-arcade/pcsx2x6/blob/v0.2.22/pcsx2-qt/QtHost.cpp).

## Guarded cohort qualification lifecycle

`QualificationCohort` composes explicit stock launch plans, protected profile-root ACL checks, exclusive lock acquisition, fresh private jobs and read-only local TCP ownership observations. It checks plan drift after locking, refuses foreign peers, and retains all locks if any owned job cannot be confirmed closed. Root identity is queried from the original process handle rather than reopening a PID. The integrated native test uses only synthetic Python child listeners, not emulator assets. A successful ownership observation is not permission to attach a relay or issue guest writes.

Linux regression on the reconciled GT3/Windows branch: 593 tests collected, 586 passed, 7 native Windows tests skipped. Native Windows and effective emulator profile isolation remain unqualified; managed Windows admission flags are unchanged. Trusted parent directories and independently initialized disposable profiles are required. ACL checks at the profile root do not prove every mutable asset is private. No Windows result is inferred from Linux mocks.

### Qualification command

`python tools/win02_qualify.py --help` lists the experimental launcher options. The default is a dry run: pass an explicit `--emulator` executable and two or more `--cabinet PROFILE GAME` pairs. Only native Windows with both `--launch` and `--confirm-disposable-profiles` starts the jobs. The JSON result distinguishes launch-plan validation, TCP ownership observations, and confirmed cleanup; it always reports `relay_authorized: false`. This command does not send any PINE requests. A launch result cannot qualify emulator guest behavior, effective profile isolation or relay admission. If cleanup is unconfirmed, the command reports failure; process-exit handle disposal is a last-resort fallback, not evidence of confirmed cleanup.

Linux regression: 599 tests collected, 592 passed, seven native Windows tests skipped. Six added CLI contract tests cover default dry run, explicit confirmation, ownership observation, missing ports, timeout, and cleanup failure. The help command passed. Native Windows execution is still pending.

## Integration policy

The proposed automatic qualification workflow was removed before merging WIN-02 because the repository owner has disabled GitHub Actions. The local test commands are recorded in [WIN-02 qualification](win-02-platform-qualification.md). No Windows runtime result or production admission qualification is claimed.
