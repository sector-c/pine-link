# GT3 USA 1.10: Windows native adapter integration candidate

**Unqualified native experiment. Do not merge or advertise Windows GT3
multiplayer yet.** This research branch is stacked on the read-only
Windows preflight and whole-Job lifetime integration in PR #31.

The new `--gt3-windows-experimental` opt-in path uses the existing
`QualificationCohort`, `OwnedGt3Process` and
`ManagedGt3Installation`. It does not introduce a second GT3 protocol.
It is intentionally independent of normal `--gt3-managed`, Cobra,
Time Crisis and ordinary automatic discovery.

## Preconditions

- Native Windows 10/11; stock retail PCSX2, not PCSX2x6.
- Legally obtained, original GT3 USA v1.10 (PBPX-95503, 8AA991B0) ISO.
- Two *disposable*, private, independently initialized PCSX2 profiles
  beneath trustworthy paths with verified private Windows DACLs.
- Distinct PINE localhost TCP slots configured inside each profile
  (e.g. 28011, 28012); no remote listener or manually launched emulator.
- Exact unmodified original game code, all patches/cheats disabled,
  no per-game INI overrides, no preexisting GT3 network initialization.
- `clang` and `ld.lld` on PATH for the original MIPS native adapter.
- No valuable memory cards, saves, save states, or shared profiles.

**Do not try the experimental writable mode until the read-only Windows
GT3 preflight has passed on the exact native PCSX2 build.** The attached
tests are synthetic Linux contract tests, not a successful Windows
emulator or native linked-gameplay test.

For an explicitly disposable research cohort, the CLI shape is:

```powershell
python pine_link.py --gt3-windows-experimental `
  --pcsx2 "C:\PiNE\pcsx2\pcsx2-qt.exe" `
  --iso "D:\Games\GT3-USA-110.iso" `
  --profiles "C:\PiNE\pine_gt3_a" "C:\PiNE\pine_gt3_b" `
  --confirm-disposable --confirm-experimental-guest-writes `
  --startup-timeout 90 --seconds 180
```

This is a *research-only* invocation, not release setup guidance.
The launcher creates only the explicitly configured owned jobs, checks
each TCP listener against its original retained Job Object process
generation, then asks the operator to pause all emulators with the
**emulator pause control** before entering i.LINK Battle. It checks
the original GT3 identity, all 14 instruction signatures and five
unconnected driver watches twice. Only then can the existing
`ManagedGt3Installation` prepare original native MIPS hooks.

The writable PINE client checks its pinned connection and original
process identity before every PINE request, and never silently
reconnects to a replacement emulator after transport loss.

## Failure and recovery

The operator must terminate **all** original owned Windows process
trees, not just the PCSX2 root processes, before the native host can
detach. GT3's existing disposable supervisor now understands this
Job Object-specific requirement.

Immediately before any native allocation or hook installation,
`PendingNativeRun.arm()` creates the exclusive file
`.pinelink-gt3-native-pending` in each protected disposable profile.
The marker is removed only after confirmed native host and entire
cohort cleanup. If any cleanup is uncertain, the marker remains and
the next attempt refuses to use the profile; never delete the marker
simply to bypass a refusal. Keep the affected private profiles for
forensic diagnosis. This research mode does not attempt hot unpatch,
hot-free or silent retry.

## Development verification

Reconstructed owner-supplied main archive at commit
`b96d64342e602ce3ac345d3a7fea4d3eaa5cd2e0`.
The combined local Linux synthetic suite passes **875 tests with 15
native Windows-only skips**. Both new source/test file hashes match
their committed GitHub blobs. Full real Windows installer, packet
exchange, latency, frame consumption, two-driver driving, race results,
crash recovery and repeated launch remain pending.

The test suite proves control flow and denial conditions, **not**
guest-side native MIPS safety or successful Windows gameplay. Leave
this pull request in draft until live qualification.
