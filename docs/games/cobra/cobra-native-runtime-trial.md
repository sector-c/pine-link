# Cobra native socket runtime trial

Experimental, isolated local pairs only. This is not normal hub admission or production Cobra support.

The retained handoff is 460 bytes in the original 624-byte routine, with independent aligned control records outside the native 2112-byte payload areas. On a fault it retains the pending request rather than releasing ownership; the entire owned session is disposed. The host validates request stability, publishes the response body, verifies readback, and publishes completion last. Uncertain writes are never retried. No direct game-layer link flags or packet injections are used.

## Qualification on 2026-12-06

Stock PCSX2x6 v0.2.22, Linux, original pinned EX and JP game executables and private profiles. Both cabinet roles were prepared in independent SRAM copies using the native checksum table. Cold original-code and context checks and installation readbacks passed before resume.

| Trial | Seconds | Sent | Received | Pre-open drops | Final mode | Final good counters |
|---|---:|---:|---:|---:|---|---|
| EX | 60 | 2594 | 2592 | 2 | 3/3 | 32/32 |
| JP | 60 | 2514 | 2500 | 14 | 3/3 | 32/32 |

Both pairs reached native socket creation, port 8020, and sustained native link recognition. EX had 37 consecutive linked samples; JP had 36. Both pairs completed and disposed cleanly. An earlier single EX trial transmitted 320 datagrams with no peer present. Initial profile setup failed once before game admission and was corrected before the successful trial. The original CHD was shared read-only in the Linux harness; a complete media before/after digest was not taken.

26 focused offline tests passed, including compiled retained ownership, dispatcher fault injection, bidirectional synthetic packet transfer and Windows copy preparation. The Linux runtime was exercised with a private scratch harness; the Windows launcher was tested for preparation, not executed on Windows. Supporting modules were drawn from the supplied repository snapshot with key runtime dependencies matched to the branch. This is not a full current-branch regression.

## Windows experimental trial (historical isolated qualification)

The beta CMD on the in-place integration candidate instead uses existing portable installations. See [the in-place integration review](cobra-native-in-place-review.md) for current invocation, risk and recovery details. The following describes the retained isolated qualification mode, not the revised default beta launcher.

From the repository root, on the research/cobra-native-socket branch:

    python -m research.cobra_native_windows

Select matching EX or JP cabinets with distinct portable installations and correctly prepared PCB1/PCB2 SRAM files. Close normal emulators, Start.cmd and other PINE clients before starting. The launcher copies the cabinets into a new directory under %USERPROFILE%\PiNE.LINK-Cobra-native-runs; allow several GB of disk space. No compiler is required. The default runtime is 600 seconds. Do not pause, reset, reload state or reconnect the experiment. Ctrl+C ends the disposable cohort. Logs: events.jsonl and, on successful completion, summary.json.

The launcher accepts the original NM00021 platform 256 manifests and either flat or nested PCSX2x6 portable profile layout. SRAM preflight checks size, markers and role fields, not the full SRAM checksum. Source dongle and SRAM digest checks run at cleanup. Original routine and fingerprint checks are performed against live memory.

First verify linked attract mode, then try cooperative selection and stage progression. Windows hotkey delivery and effective runtime data paths are unqualified. No full cooperative gameplay, stage transition, reader/printer coexistence, dropout/rejoin, or production lifecycle qualification is claimed. Cold observation is not an authenticated guest instruction pointer; the 1-second modeled receive timeout and queue capacity are experimental choices. This trial is deliberately separate from the normal hub and does not replace existing Cobra support.
