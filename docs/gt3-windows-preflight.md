# GT3 USA 1.10 Windows managed-port phase 1: owned, read-only startup

**Research-only. Does not enable GT3 Windows multiplayer or install any guest
hooks.** Existing Linux GT3 managed launch and all current protocols are unchanged.

The Windows port begins with the same strict process-ownership model as Cobra's
Windows Cabinet Manager: `QualificationCohort` locks independently prepared,
protected private profiles; launches every PCSX2 instance into its own Windows
Job Object; pins each configured localhost TCP PINE endpoint to its owned process
handle; checks the exact original GT3 USA 1.10 executable and unconnected driver
state; and disposes every owned emulator before releasing profile locks.

## Development invocation

Only use private, inactive, disposable Windows profiles provisioned with protected
current-user/LocalSystem DACLs and independent BIOS, memory cards and settings.
The preflight intentionally rejects ordinary unprotected user profile roots.
Use a **retail PCSX2 Windows executable**, not PCSX2x6, and an original GT3 USA
1.10 ISO. Both emulator instances must have their own PINE TCP port in their
private `inis/PCSX2.ini` and `EnablePINE=true`. Set `EnableCheats`,
`EnablePatches`, `EnableWidescreenPatches`, `EnableNoInterlacingPatches`, and
`SaveStateOnShutdown` explicitly to `false`. Per-game INI overrides are refused.
The original executable, ISO and original profiles are never modified by this tool;
the disposable profile copies may be written by PCSX2 itself.

Run from the PiNE.LINK repository root:

```powershell
python pine_link.py --gt3-windows-preflight `
  --pcsx2 "C:\PiNE\pcsx2\pcsx2-qt.exe" `
  --iso "D:\Games\GT3-USA-110.iso" `
  --profiles "C:\PiNE\pine_gt3_a" "C:\PiNE\pine_gt3_b" `
  --confirm-disposable --startup-timeout 90
```

The tool launches exactly these two owned PCSX2 instances (up to eight distinct
profiles are permitted in the probe, not a claim of eight-player racing), waits
for each original owned TCP listener, then prompts you to pause **all** emulators
using PCSX2's emulator pause control before entering i.LINK Battle.
After confirmation it re-verifies that each PINE socket still belongs to the
correct owned process generation, that the VM reports *paused*, all 14 code
signatures match, and that the driver is initialized but not yet connected.
Each command is either PINE metadata or read-memory. Guest writes and unexpected
PINE commands are rejected by `OwnedGt3Reader`.

A successful report explicitly states `qualified_for_guest_writes: false`.
The process job is closed at the end of the test. On any failure, all owned jobs
must be confirmed exited before the launcher releases profile locks. If cleanup
cannot be verified, the tool fails closed. Do not remove any outstanding locks
or pending markers to force another run.

## Remaining integration gates

1. Qualify the new read-only probe against **two real native Windows PCSX2
   instances**, including mismatched disc, foreign/duplicate listener, reset,
   crash, port takeover and complete job cleanup tests.
2. Add a narrowly scoped authorized Windows GT3 writer, distinct from the
   read-only backend. It must bind the original Job Object generations to the
   PINE connections, and provide the `poll/terminate/wait/kill` lifecycle
   expected by `ManagedGt3Installation` without allowing arbitrary PID attach.
3. Verify the Clang/LLD Windows build of the identical GT3 native MIPS adapter,
   all fourteen patch sites, repeated installer readbacks, and fail-closed
   guest lifetime disposal on real Windows PCs.
4. Reproduce two-driver Compete/Compete native motion, full race and results,
   cancellation, repeated launches, and independent portable profile/media
   handling before claiming supported Windows GT3.

Linux synthetic tests of these contracts do not qualify native Windows.

## Phase 1B: complete Windows Job Object disposal bridge

`platforms/windows_gt3_process.py` adds `OwnedGt3Process`, a generation-bound
Popen-style adapter for `ManagedGt3Installation` and its disposable supervisor.
It accepts only the exact `CabinetProcess` created by the current
`QualificationCohort`; it cannot adopt arbitrary PIDs. The new cohort
`dispose_member()` requires the entire owned Job Object to close with an
observed root exit code before its slot is marked disposed.

A root PCSX2 process can exit while descendants remain. For that reason the
GT3 supervisor now checks `requires_owner_disposal` as well as
`poll()` during cleanup. The native resident host cannot be detached merely
because a root exited. If whole-job cleanup fails, the cohort retains its
blocked job and profile locks, refuses replacement, and preserves fail-closed
behavior. Existing Linux Popen-style disposal is unchanged.

The new code does **not** connect Windows GT3 to writable native installation.
A separately authorized writable PINE client and the corresponding Win32
cohort integration are still pending. The `--gt3-windows-preflight` route
remains read-only, and `main` remains unaffected by this draft branch.

### Integrated offline regression

Checked against the exact owner-supplied main archive
`b96d64342e602ce3ac345d3a7fea4d3eaa5cd2e0`:
841 baseline tests passed, 15 skipped; the reconstructed combined tree
including expanded preflight checks and nine new Windows Job lifecycle tests
passed 865 tests, 15 skipped, on Linux. Python compilation and CLI
`--help` passed. Windows-specific native cases were skipped; real Windows
PCSX2 runtime and adapter injection remain **unqualified**.
