# Stock PCSX2 debugger as a candidate exclusive GT3 allocator entry

Research attempt: November 27–28, 2026 UTC. **No safe debugger-assisted native allocation was established.** All actions used a disposable original GT3 USA v1.10 / PCSX2 2.9.129 EE-interpreter profile. The ISO, BIOS and emulator binary remained unchanged.

## Motivation and source verification

The built-in Qt debugger (with PCSX2 advanced settings enabled) can pause guest execution and edit EE registers/program counter. Its implementation is present in the user-provided source: pcsx2-qt/Debugger/RegisterView.cpp, DisassemblyView.cpp and pcsx2/DebugTools/DebugInterface.cpp, including R5900DebugInterface::setPc/setRegister. This could potentially replace the earlier **unowned 1 KiB temporary bootstrap** in a disposable research environment. It is **not** a documented production PiNE.LINK guest-call API and has no automatic CPU-context preservation or transactional restoration.

## Live disposable attempt

A new isolated profile used local PINE slot **28038** with original stock GT3 identity PBPX-95503/8AA991B0/1.10, original heap base 0x004B2C10, recompiler disabled and compatibility patches off.

- An initial debugger pause stopped at the kernel idle path **0x00081FC0** with all-zero general-purpose registers. There was **no usable guest stack**; the test correctly rejected jumping to the allocator from this context.
- A later pause found game thread 14 in a valid active context: PC **0x00260DD0**, stack pointer **0x70001500**, original return address **0x00261208**. An execution breakpoint was set for the original PC 0x00260DD0.
- While paused, debugger register edits set a0 = **64**, a1 = **32768**, ra = 0x00260DD0, and pc = native GT3 memalign entry **0x0026C428**. Arguments, PC and stack were visually verified before resuming.
- **No expected return breakpoint was observed.** The resumed VM reached high kernel code near 0x800123A8; a subsequent pause showed v0 = 0. The global allocator remained initialized, but no unambiguous new native-owned 32 KiB allocation or verified free was observed. There is no basis to claim this debugger invocation succeeded.
- The disposable PCSX2 and Xvfb process groups were terminated. No installed game hooks or native worker were left behind and no proprietary files were committed.

## Result and remaining gate

The Qt debugger can edit EE CPU state, but **this trial did not establish exclusive native bootstrap entry or reversible CPU-context manipulation**. The full 128-bit EE registers, HI/LO, stack and instruction-cache state were not snapshotted/restored atomically. Jumping through an arbitrary active game thread is not a safe substitute for the temporary staging buffer.

A qualifying debugger approach would require a guaranteed EE function-call entry/return trap, complete saved CPU context, independent native Rep ownership verification, confirmed native release and a non-GUI repeatable control path. Until that exists, the exclusive-bootstrap requirement remains **open**.

The already demonstrated seven real original-game PFIM control requests and prior native-owned adapter/worker lifecycle experiments remain separate positive evidence, but they still depended on a temporary initially unowned first stage. Do not reclassify this negative debugger attempt as a successful install.
