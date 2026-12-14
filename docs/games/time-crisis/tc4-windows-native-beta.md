# TC4 native socket Windows beta (experimental)

This opt-in launcher ports the Linux-qualified automatic fileless TC4 socket
research to Windows, without enabling writable TC4 discovery in the normal hub.
The Windows keyboard, portable data path and native TCP relay have not yet been
qualified live. The existing four-frame TC4 diagnostic stays available unchanged.

Normal `Start.cmd` uses non-blocking completion. For this research harness,
set `TC4_RPC_COMPLETION=nonblocking` before running it; see [TC4 non-blocking completion](tc4-nonblocking-completion.md).

## First-stage test

Close all prior emulators, `START_RELAY.cmd`, and other PINE clients. Use stock PCSX2x6
0.2.22 with a separate, working **flat portable** installation for each cabinet
(`pcsx2-qt.exe` beside `inis/PCSX2.ini`); use trusted inactive templates and the
original NM00032 System Super 256 `.acgame` assets. The launcher copies both
portable installations and selected game subdirectories to a fresh private run
directory. This can require several GB of disk space. It refuses ambiguous
nested profile layouts, unknown ELF hashes, nonlocal/reparse paths, and failed
ownership/startup checks. Original files are never patched. Keep other apps and
keyboard/pause controls away from the emulators during startup. Once linked,
use ordinary game inputs and choose mirrored cooperative mode.

For normal use, run `Start.cmd`, then boot both cabinets yourself. The
optional managed research harness is available from the repository root:

```cmd
python -m research.tc4.automatic_windows --exes "C:\Games\Emulators\SYS2x6\pcsx2-qt.exe" "C:\Games\Emulators\SYS2x6-P2\pcsx2-qt.exe" --games "D:\Games\TC4\NM00032-JP.acgame" "D:\Games\TC4\NM00032-JP-2P.acgame" --output "%USERPROFILE%\TC4-native-test-01" --seconds 1800 --confirm-disposable
```

The executable and manifest paths are examples; use your actual files. The
output directory must not already exist; its parent must exist. The two
cabinet copies are retained for diagnostics. Default PINE slots 28011/28012,
30-minute cap; use `--slots` for an explicitly different pair, or
`--linked-samples 1 --seconds 90` for a short startup-only test. The 360-byte
shim is the existing research assembly compiled with the qualified MIPS
assembler; `rpc_handoff.hex` is its SHA-256-checked byte representation so
Windows does not need clang. No modified TC4LOAD is generated.

After the first sample with link 3 on both roles, verify both players reach
cooperative combat. Record stage completion, scores, visible desync, any
continue/rejoin behavior, and the `events.jsonl` and (on bounded normal
completion) `summary.json` in the printed run directory. Ctrl+C ends the
run and closes the owned cabinet pair; the logs already written remain.
Do not reset, load states, pause, reuse old copied profiles, or start another
relay while this experiment owns the VMs. Any fault requires a new cold pair.

The launcher's private Windows Job Objects, process creation-time evidence,
strict loopback peer verification, original code fingerprint, cold paused
boundary, pinned connections and two-cabinet readback barrier are mandatory.
The normal Windows backend remains observation-only for managed admission.
The new window controller posts ordinary configured N/Space hotkeys only to
an unambiguous visible owned TC4 window; whether this works on Windows Qt is
an explicit qualification gate. If the hotkey or effective portable profile
is wrong, the cold-window search must fail rather than adopt a running VM.

Linux combat is qualified previously; no Windows live or complete-stage result
is claimed by this patch. The 30-minute duration cap is for hands-on testing,
not proof of endurance. A physical AN986/IOP implementation is not provided.
