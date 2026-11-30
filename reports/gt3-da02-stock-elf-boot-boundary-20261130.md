# GT3 DA02: stock ELF-owned bootstrap boundary, source and live qualification

**2026-11-30. Controlled research only.** Original GT3 USA v1.10 disc, stock PCSX2 Linux 2.9.129, independently launched disposable VMs. The existing PFWE/ACK/replay code and managed path are unchanged. **This is a qualified boot-time entry/rendezvous, not the finished native installer or arbitrary-time attachment.**

## Critical safety finding

The historical 1 KiB bootstrap "code cave" `0x0049ED40..0x0049F140` is **exactly the receive-frame region recorded in the existing** `research/gt3/gt3.u.110.protocol`: `receive_frames=0x0049ED40` and `send_frame=0x0049F140`. This region cannot be considered unused or an exclusively owned executable buffer. Earlier one-VM native STATUS tests showed results under their controlled prelink conditions, but do **not** qualify use of this memory during real i.LINK network traffic. The previous `build_bootstrap()` now refuses absent `confirm_disposable=True`; no production installer uses that path.

## Source audit: exact PCSX2 limitation

Stock PCSX2 2.9.129 `pcsx2/PINE.cpp` processes reads/writes on the separate IPC thread through `vtlb_ramWrite`; `MsgStatus` is an observation, **not a CPU/IOP execution lease**. No stock PINE command exposes atomic guest executable installation, a guest call, continuous stop, or JIT flush. Directly writing an original executable hook into an arbitrary unowned running VM therefore remains unqualified.

A separate bounded **Linux ptrace** diagnostic on an owned stock VM identified its sole `CPU Thread`, stopped that host execution thread with `PTRACE_SEIZE`/`PTRACE_INTERRUPT`, and observed its separate `PINE Server` continue answering the original GT3 identity and guest reads. Debugger detach left the same emulator alive. This was read-only and does not establish a supported, portable OS lease or a guest allocation/cleanup contract for unrelated user-launched processes.

## Supported stock PCSX2 alternative, actually executed

Stock PCSX2 has `-elf FILE` (boot ELF override). The exact `PBPX_955.03` loader extracted from the user-supplied original USA 1.10 ISO is 274,836 bytes, SHA-256 `00a9bec4b54ff2557c3f362de935d4416456f6a979bcd15db94ca500720c7d3b`. Unmodified extraction passed a stock `-elf` live boot and preserved retail PINE identity `('pbpx-95503','8aa991b0','1.10')`.

An opt-in research builder `research/gt3/elf_boot_override.py`, with strict exact-original SHA and PT_LOAD validation, creates an externally selected **ELF override** with: (1) separately loaded **RX** 4 KiB region at `0x01050000`; (2) **RW** 4 KiB handshake region at `0x01052000`; and an entrypoint redirected from the loader's original `0x01000008` to the new RX bootstrap. There are **zero PINE executable writes, zero PCSX2 .pnach files, no Cabinet Manager, and no changes to the original ISO**. The guest writes a marker `0x504c4e4b` into the RW region, polls a data word `0x41434b21` with a **finite** loop, then jumps back to the original loader entry.

Two independent **successful stock-emulator live trials** used the final bounded-loop source. On the positive trial, guest execution of the ELF-owned bootstrap marker was observed, the PINE client wrote **only the separate data-page command**, and stock GT3 reached the original native initialization: original malloc code `0x0026C3AC=0xFFB00000` and original SIF context `0x004AB140=0xAC1DCAFE`. VM and Xvfb exited **0/0**. On the negative/no-host trial, the guest bootstrap marker appeared, the harness **withheld all PINE writes**, and after the finite wait the **same original GT3 initialization** was observed; VM and Xvfb exited **0/0**. The first excessively long wait-loop experiment was inconclusive and was corrected to a bounded `0x08000000` iteration count rather than advertised as a success.

The final exact tested research override hash is `1f27d10534e811427fa3f5b21ead8f2cbe7aff1773ef9d15cf0e15123490b3ea`. It includes **user-owned original GT3 ELF bytes**, so it is **not committed or distributed**. Its stock PINE CRC is `1bc5bcda`, not retail `8aa991b0`; existing original-game identity gates must **not** implicitly accept the modified ELF as unmodified GT3. The `ELF` generator's output was byte-identical to the locally tested ELF. Six focused new tests plus nine prior guest-commit builder tests passed, **15/15**.

## Remaining boundaries

A critical limitation was observed: the ELF-owned high memory segments are **overwritten during original GT3 core startup**. They are valid owned execution regions **at ELF entry**, not persistent native reservation. The data-page command acknowledgement itself can disappear when the game loader runs, so success is established from original GT3 game initialization, not permanent boot-mailbox values.

To finish this architecture, a guest-side loader must hand the verified payload from this supported boot entry to **GT3's own native allocator after the main core is initialized** and reuse the previously tested 14-hook guest commit, with reset/abort and mid-commit fault handling. This has **not yet been implemented or live-qualified**. Separate OS thread stopping is a Linux-only exploratory option, not a substitute for the missing stock PINE execution contract. Arbitrary-time unmodified-game hot attachment, non-destructive post-commit removal, and actual two-VM multiplayer remain pending.

Reproducible source and logs (no emulator, ISO, BIOS, or copyrighted boot-ELF bytes) were exported in `gt3_da02_boot_boundary_evidence_20261130.zip`, SHA-256 `645daec6d32adb1e38a63cf53996184269b694955935c4d68cf99ff787fcb9fe`. Live positive log SHA-256 `433ba8ce883de67c0c4e9503c307d5c3f8cec4c65f3e23aa059f3538bb7be2c6`; no-host fallback `21edfc9f9d2294b708c59fb1f8a16f18e424509a003ec65f8931f2125a8cd995`; read-only OS-stop `db1c0dd92ce955085111e3cf932a91e079b82ef7d77dee1f1ec575424bff9919`.

**PR #38 remains draft. Do not enable unattended PINE executable writes or claim completed independent GT3 installation on this result.**
