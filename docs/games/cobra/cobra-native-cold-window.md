# Cobra cold-window observations and candidate control-region geometry

2026-12-06, research branch only. Read-only original-game observations; no
shim, guest-memory write, modified executable or live network provider.
Each Linux PCSX2x6 0.2.22 boot used one private disposable cabinet with
original supplied assets and a private Xvfb display. PINE process identity
and connection epoch were pinned to the owned emulator. Full original
routine bytes were compared to the exact hash-qualified CBRLOAD; the eight
revision fingerprint words, all 48 RPC context header words and native
configuration bind-success word were read twice with unchanged VM metadata.
These observations are not atomic and do not prove the EE PC, thread stack
state or absence of an indirect reference.

## Candidate geometry

The 624-byte original RPC envelope routine (EX and JP independently
identified in the prior caller-replay report) can geometrically accommodate
488 bytes of code, two distinct 64-byte-aligned 64-byte control records,
and 8 bytes of trailing alignment. This is a footprint calculation only.
Neither region has been claimed or written. Both native 2112-byte RPC
payload allocations remain outside the candidate region. No compiled shim,
code/data alias or JIT coherency qualification has been performed.

## Live cold-window results

Three successful supervised experiments, using StartPaused, ordinary
resume, read-only first-full-code observation, then ordinary pause:

| Revision | First full code observed (s) | Paused sample (s) | Repeat (s) |
|---|---:|---:|---:|
| EX | 6.938 | 6.985 | 7.187 |
| JP | 6.537 | 6.595 | 6.796 |
| EX repeat | 5.281 | 5.329 | 5.530 |

All six paused samples matched original code and anchors, with all 49
observed context/flag words zero. Each initial paused sample was unloaded
and all 49 words zero. Times are relative to local emulator launch,
not a portable boot schedule. PCB2 was not tested. Separate running
read-only EX and JP boots each recorded three matching cold samples:
EX 6.078..6.481 seconds, JP 4.418..4.821 seconds.

An earlier 60-request frame-advance attempt observed no code load.
A resume attempt stayed paused until tool interruption, and a normal
running boot found cold code but failed to pause within its deadline.
Inspection of the GUI revealed a modal Cubeb audio initialization error
(fallback to null output). After manually inspecting the dialog and
dismissing it on the private display, the GUI-based resume/pause
experiments above succeeded. The earlier 60 requests are not evidence
that 60 guest frames executed. The interrupted run terminated with
an X11 shutdown error. All test processes were absent after the final
runs. No full source-media before/after digest check was made.

## Tests and limitations

Seven new focused methods plus the previous 24 methods passed (31 total,
zero failures/skips) with both original local ELFs and exact prior
arcade_profiles and pine_sol blobs. Python compilation passed. The
observer rejects running status by default; an explicit running mode
is read-only too. It cannot authorize installation. The local GUI
experiment driver was not generalized or committed. It used the
existing disposable-profile preparation and ordinary X11 inputs.

Reproduction of offline checks:

    COBRA_EX_ELF=/private/ex/CBRLOAD COBRA_JP_ELF=/private/jp/CBRLOAD python -m unittest research.test_cobra_cold_window research.test_cobra_socket_replay research.test_cobra_interface_replay research.test_cobra_native_socket_contract research.test_cobra_native_windows_observe -v

Next: qualify the independently owned handoff storage and compiled
replacement contract, then establish a safe installation boundary with
actual execution-state evidence. The current samples are insufficient
to establish memory ownership or permit a live code replacement.
The Windows gameplay test remains premature. Main, production Cobra,
readers and TC4 are unchanged.
