# DA02: stock PCSX2 two-phase native installation with .pnach

**Date:** 2026-11-30
**Game:** Original Gran Turismo 3 USA v1.10, CRC 8AA991B0
**Emulator:** Unmodified stock PCSX2 2.9.129 Linux, software renderer
**Outcome:** Complete resident adapter installation, real game-side native worker execution, PFWE STATUS ACK and read-only IPC reconnection **passed in a disposable research VM**. Production and arbitrary-time non-owning attachment are NOT qualified.

## Method

The external research harness independently launched one disposable PCSX2 with isolated profile; it did not use Cabinet Manager. The common PiNE.LINK hub observed the original game in pre-link state and stopped **before** native staging. Native pause was used only for read-only preflight. The native allocation plan was computed from the unchanged GT3 heap structures and original integration anchors. It selected arena base 0x00AFC440, a 32-KiB candidate with 11 heap metadata edits, an unchanged 2,736-byte experimental PFWE STATUS-ACK guest image (684 words), and 14 original hook replacements. Code region and mailbox were initially zero. Generation label: 2341035420.

**Pine.write_words was explicitly replaced with an exception-raising function throughout both installation phases.** No PINE guest writes were possible through that client during installation.

PCSX2 F9 Reload Patches applied two successive, disposable per-game patches while the VM was running:

1. **Reserve and stage** 695 EE word commands: 11 heap metadata edits and 684 code words. Read-only PINE confirmed all exact words. Remove patch file and F9 again; staged image remained unchanged.
2. **Activate** the 14 original EE hook words through another .pnach/F9 reload. Read-only PINE confirmed all 14 hook words and the exact entire code image. Remove patch file and F9; guest image and hooks remained intact.

PCSX2's own log independently reported 695 game patches active at 19.0059 seconds, then none after removal, then 14 game patches active at 20.9410 seconds, then none after the second removal.

The game proceeded through the genuine Arcade > i.LINK Battle menu. The original native PFWE handler address 0x0026E5C0 changed to adapter target 0x00AFC790. Native guest evidence: handoff=1, ready=1, thread ID=21, generation=2341035420, fault=0. Worker heartbeat advanced from 33 to 111.

**After** both installation phases were complete, the harness restored the PINE guest write method **only for the already-tested mailbox callback publisher**. One synthetic two-member STATUS event was submitted: the game acknowledged returned ID=1, returned generation=2341035420, fault=0, mailbox event state=0. The game native 76-byte status block exactly matched the published payload. This callback publication did write through PINE, but installation did not.

The original IPC client closed while PCSX2 was alive. An independently opened client observed the same handler, generation and heartbeat 235. Both IPC clients closed while PCSX2 remained alive. Finally, the disposable research process supervisor cleaned up emulator, hub and Xvfb, each with exit code 0. Cgroup OOM and OOM-kill counters stayed zero.

## PCSX2 source-level execution context

In the supplied stock PCSX2 2.9.129 source:
- pcsx2-qt/QtHost.cpp: EmuThread::reloadPatches() is queued onto the emulation thread and calls VMManager::ReloadPatches.
- pcsx2/Patch.cpp: the per-game patch list is loaded and its continuously applied commands run in ApplyVsyncPatches. Reloading removes future application but does NOT roll back previous guest writes.
- pcsx2/Memory.cpp: EEMemoryInterface::Write32 calls memWrite32, unlike the bare PINE thread RAM-copy path.
- common/MemoryInterface.cpp: IdempotentWrite32 checks existing data before attempting a write.

Together with the preceding live +1 -> +2 -> +1 executed-worker experiment, this gives evidence for a supported stock emulator-managed code patch path. It is **not** a conditional atomic installer: 695 and 14 writes are separate patch phases, continuously reapplied at VSync until removed, with no guest-owned heap compare/commit or reliable rollback.

## Reproducibility and limitations

Local archived evidence:
gt3_da02_pnach_two_phase_native_evidence_20261130.zip
SHA-256 084c973f6674782ce180f242c2c15d69867fa5066e73622ea3b1415f0435c32e.

Contains the exact research harness, console log and PCSX2 emulog, but no copyrighted game/BIOS files. The harness is not a general-purpose installer and hardcodes the ephemeral scratch environment. Exact successful script SHA-256:
0057e97097631aead63173361bf6b36ebf6699329e0e4ea553bd9e4540117fed.
Successful live log SHA-256:
2115921a74a573a12be3bb5b5fc853b35bf6d8db1849fca593e4b8f020ea5b92.
Source PCSX2 ZIP SHA-256:
623107a631e5d1b4571875146991e8bc91334164cdc2231fabf89e2b0548586a.
A success marker and three normal process exit codes were recorded.

Earlier **harness-only** failed attempts did not modify the guest with PINE and exited their owned test VMs: PINE connection snapshot was requested before connecting; the X11 focus did not pause; and one post-success guest-field index assertion was wrong. The corrected final run completed all checks.

## Scope of evidence and DA02 remaining gates

**Established in a controlled disposable test:**
- Supported stock-PCSX2 F9 patch loader can install both the entire original resident adapter and all integration hooks without using PINE to write guest memory.
- The resulting worker actually executes and processes a native PFWE STATUS callback, preserving the prior generation/ACK baseline.
- The original emulator remains running across PINE observer disconnection and reconnection.

**Not established:** a reliable atomic 32-KiB heap reservation and 14-hook activation transaction; protection against guest heap mutation or mid-write reset; authenticated VM reset/savestate epoch; safe non-owning rollback/hot-free; automatic recovery of outstanding native PFIM/PFIS work; supported unattended F9 triggering; independently launched two-emulator multiplayer. The harness still owned its sacrificial VM so it could safely stop it on faults. None of this authorizes use against a non-owned running emulator.

Keep PR #38 **draft**. The next meaningful trial is a same-process VM reset and explicit fresh-generation restaging under quiescent test conditions, followed by investigation of guest-owned installer atomicity and safe non-owning recovery before any production auto-attach.
