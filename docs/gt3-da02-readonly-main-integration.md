# GT3 direct attachment: safe research components on main

This integration adds **read-only and offline** GT3 DA01/DA02 research diagnostics to the existing PiNE.LINK `main` branch **without replacing newer Cobra, built-in card reader, Windows, or hub admission code**.

## Included

- `research/gt3/direct_attachment.py`: a standalone **read-only** Linux Unix-socket PINE probe for original GT3 USA v1.10, which checks fixed executable signatures, pins the emulator PID/socket/connection generation, samples native state and closes **only its IPC connection**.
- `research/gt3/native_boundary.py`, `direct_resident_lease.py`, `native_session_lifecycle.py`: read-only SIF/native observation, explicit adapter generation/handler continuity checks and permanent rejection of ambiguous resets, lost IPC, changed executable hooks or stale callbacks. **No authenticated savestate epoch** is claimed.
- `research/gt3/pfwe_ack_evidence.py`, `pfwe_runtime_gate.py`, `callback_retirement.py`: offline-only generation-bound ACK/replay/cancellation bookkeeping; retiring a host expectation does not undo work already done inside the guest.
- Corresponding focused synthetic tests and archived original-game PFIM/PFIS live qualification reports. These reports document research experiments, **not** unattended production admission.

Standalone diagnostic on Linux, for one or two separately running and **original** GT3 USA v1.10 instances, where the endpoints exist:
```bash
python -m research.gt3.direct_attachment /absolute/path/to/pine-7651.sock /absolute/path/to/pine-7652.sock
```

This command only observes. A matching result always reports `installation_allowed=false`. No cabinet process is started or adopted. It never installs the adapter, claims write authorization, creates a session, or takes ownership of PCSX2.

## What the live research did and did not prove

- The separately controlled original-game dual-VM experiment progressed through i.LINK Battle negotiation and into Super Speedway, using guest-native PFWE MESSAGE/RESET handling and real PFIS traffic.
- The five-minute endurance test held **331.61 seconds** of bilateral original-game PFIS, **7,136 completed frames per VM**, zero observed PFIS failure/future/cancelled replies and fault=0 on both workers.
- **No full race completion was demonstrated.** Neither screenshot showed both cars finishing; acceleration was applied but effective steering was not, and both cars remained on lap 1/2. The endurance test is not a race finish proof.
- Experimental writable native installation still required independent disposable PCSX2 ownership and a debugger-stopped EE CPU-thread staging boundary. Stock PINE does not provide an authenticated guest reset epoch or a supported full EE/JIT/IOP atomic installation lease.

## Deliberately excluded from main integration

The GT3 research auto-installer, patch/heap bootstrap, modified native PFWE resident, guest callback four-word experimental runtime patch, experimental automatic hub writer/recovery admission, and any change to the production managed relay are **not enabled or integrated by this commit**. They remain isolated on draft **PR #38** for later engineering and safety qualification. No new default CLI flag or behavior change to Cobra/card-reader/game discovery is introduced.

**Regression:** Selected read-only/offline tests passed locally on the supplied research source snapshot (75 tests for the direct observer, native boundary/lease/continuity and PFWE evidence/runtime modules). This is not a fresh cross-platform test of the integrated `main` tree; run the repository CI and verify main-specific dependencies before promoting a release.
