# DA02: stock Linux PCSX2 EE-thread suspension, PINE availability and fail-safe tracer loss

**Date:** 2026-11-30. **Status:** research-only; does **not** qualify unattended installation or resolve bootstrap-memory ownership.

## Why this experiment was necessary

The DA02 PINE-only guest-commit demonstration used a 1,024-byte bootstrap at `0x0049ED40..0x0049F13F` and state at `0x0049F000`. The existing original GT3 US 1.10 research profile `research/gt3/gt3.u.110.protocol` identifies `receive_frames = 0x0049ED40`, and the original-code anchor at `0x0022D054 = 0x24A5ED40` corroborates that incoming-frame address. These bytes are therefore **not** an owned code cave. PINE status == running/paused and repeated readbacks cannot confer ownership. Do not use that bootstrap on a user-owned VM; a later incoming-frame exchange may overwrite bootstrap bytes.

## Environment

- Stock, unmodified **PCSX2 v2.9.129 Linux** extracted from the user-supplied `PS2-RevEng.7z.001/.002`, with original user-provided **GT3 USA v1.10** in a disposable owned process.
- GT3 PINE identity observed: `PBPX-95503 / 8aa991b0 / 1.10`.
- The original game instructions remained `0x0026C3AC = 0xFFB00000` (malloc intercept site) and `0x0022D054 = 0x24A5ED40` (incoming-frame pointer anchor).
- Writable Linux `XDG_RUNTIME_DIR=/tmp`, PINE socket `/tmp/pcsx2.sock.7651`. On this runtime, using the inherited `XDG_RUNTIME_DIR=/run/oai` initially caused stock PCSX2 PINE bind failures; changing it corrected the issue. Emulator process **PID 1057**, EE **CPU Thread TID 1060**, separate **PINE Server TID 1063**.

## Actual stock-binary experiments

1. Applied **`PTRACE_SEIZE` + `PTRACE_INTERRUPT`** to the exact EE `CPU Thread`, waited for an acknowledged ptrace stop; the PINE thread was **not** suspended.
2. Measured `/proc/1057/task/1060/schedstat`: **149,657,021 ns** CPU execution over the baseline interval; **0 ns** execution in the 400-ms stopped interval; **199,879,709 ns** CPU execution after `PTRACE_DETACH`. PINE status and original game identity/instruction readbacks remained available while EE was stopped. A new independent client reconnected after detach.
3. In a separate disposable trial under the *same* acknowledged EE stop, PINE performed a **temporary, reversible data-only** `Write32` at `0x01FFFFFC`: original `0x00000000`, transient marker `0xA5A55A5A`, then original `0x00000000` restored and verified **before CPU resume**. A post-resume PINE client again read `0x00000000`. This address is **not** a qualified guest-owned allocation. No executable, GT3 hook, or adapter bytes were written.
4. In another trial, a dedicated ptrace controller stopped TID 1060 and was deliberately killed with `SIGKILL` **without manual detach**. CPU execution remained **0 ns** during the 400-ms stop, then advanced **197,304,280 ns** after controller death. Stock PCSX2 PID 1057 remained alive; PINE reconnected and returned the same original GT3 identity and instructions. No VM or emulator relaunch was required.

These are live execution and IPC observations, not merely synthetic tests or successful RAM readback.

## What this establishes and what it does not

**Established on this disposable Linux environment:** `PTRACE_SEIZE/INTERRUPT` can produce a positively acknowledged host EE-thread stop while stock PINE remains responsive, allowing bounded read-only observation and transient reversible *data* writes. Detach and abnormal tracer termination returned CPU execution without requiring PCSX2 to exit. The PINE `MsgStatus` result remained `Running` during external EE-thread stop; **it is not evidence of host quiescence**.

**Not established:** arbitrary user-owned PID attach permission (different Linux Yama, UID, sandbox or Windows conditions); exclusion of UI-driven VM reset, savestate load or other PCSX2 threads/MTVU/GS; a global IPC/EE/JIT atomic memory transaction; coherent executable hot-patching; stable allocation ownership of the bootstrap; a safe native allocator reservation; mid-commit 14-hook rollback; safe unload/free; or two-emulator multiplayer. An OS-thread stop alone **does not** fix the occupied `0x0049ED40` receive-frame buffer. `PTRACE_DETACH` does not invalidate compiled EE code.

## Engineering decision

1. **Disqualify `0x0049ED40..0x0049F13F` as bootstrap storage**, including the overlapping `0x0049F000` state mailbox. Preserve existing positive and corruption-rejection evidence but do not reuse this cave for unattended deployment.
2. Treat a narrow, user-authorized **Linux ptrace EE-thread lease** as a possible *research* foundation only. Before installing executable bytes, establish genuine guest-owned bootstrap allocation, account for VM reset/savestate and all concurrent guest-accessing threads, and demonstrate the JIT transitions on both cold and previously compiled code.
3. If unrestricted stock PINE attachment remains a product requirement, note that current stock PINE has no suspend/lease, allocator invocation, or transactional guest-code execution command. No safe fully unattended arbitrary-VM installer has been demonstrated with stock PINE alone.
4. Do not modify the established PFWE handler, generation-bound STATUS ACK/replay rejection or managed relay. **Keep PR #38 draft** and prohibit production direct writable activation until those additional gates pass.

### Evidence files

The same-turn downloadable evidence bundle includes the exact research scripts `verify_cpu_thread_pine.py`, `disposable_pine_write_under_stop.py`, `verify_tracer_exit_recovery.py`, JSON results, and the unmodified emulator's test log. No BIOS, disc image or emulator binary is included.
