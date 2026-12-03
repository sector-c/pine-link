> **Interpretation updated after live CORE allocator testing.** The kernel's bulk-clear routine is real and verified in live EE memory, but its invocation at the GT3 wipe event was never traced. GT3 CORE's own first-use global heap initializer at `0x0026C228` calls `memset` over `[0x004B2C10,0x01F00000)`, encompassing the former bootloader at `0x01000000`. Two live boots show the bootloader present while this heap is uninitialized and absent when it becomes initialized. Consequently, GT3's heap clear is now the *stronger direct explanation* for the observed wipe. See `reports/gt3-core-global-heap-lifecycle-20261201.md`. Do not attribute the wiping event uniquely to the BIOS based on this report.\n\n# GT3 original BIOS user-memory clear: verified matching live EE kernel site

Date: 2026-12-01

## Test materials
- Original PS2 BIOS `scph39001.bin`, SHA-256 `f4c948e61a291d4b3f92a141e550cf8357204287a31ff784caccbedaef910c9d`, 4,194,304 bytes
- GT3 USA v1.10 `PBPX_955.03` and decoded original CORE image
- PCSX2 2.9.129, Xvfb, isolated profile, PINE read-only socket
- The ISO remains partially extracted: results establish early boot and kernel memory, not game completion

## External reference that explains the observed memory lifecycle
PS2SDK `sbv_patch_user_mem_clear` documents the standard kernel's user-memory clear on program restart. Its source searches the EE kernel address range `[0x80001000, 0x80080000)` for:
```asm
lui a0, 0x0008
jal InitializeUserMemory
ori a0, a0, 0x2000
```
The `ori` is the JAL branch-delay slot and forms initial address `0x00082000`. Source: https://ps2dev.github.io/ps2sdk/patch__user__mem__clear_8c_source.html and https://ps2dev.github.io/ps2sdk/patch__user__mem__clear_8c.html .

## Locally reproduced evidence
1. A byte-accurate scan of the user's original BIOS found **exactly one** matching 3-word sequence at ROM offset **`0x003AB1F8`**. The words are `0x3C040008, 0x0C0038E8, 0x34842000` (little endian); the JAL target low 28 bits decode to `0x0000E3A0`.
2. In a separate live original-GT3 boot, read-only PINE scanned every aligned 4-byte word of kernel memory **`0x80001000..0x8007FFFC`** in 3.67 s, after both boot and CORE entry signatures had loaded. It found **one matching sequence**:
   - `0x8000DA58: 0x3C040008` (`lui a0, 0x0008`)
   - `0x8000DA5C: 0x0C0038E8` (`jal 0x8000E3A0`)
   - `0x8000DA60: 0x34842000` (`ori a0, a0, 0x2000`)
3. Previous independent runs of the same boot already demonstrated that the bootloader code and other upper-memory samples were cleared while the CORE entry and i.LINK dispatch remained original.

This establishes that the documented clearing sequence exists **both in original BIOS ROM and the emulated live kernel** and matches the observed cleared address range. It is substantially stronger than attributing the observed effect to an unknown GT3 allocator.

## What is not yet proved
- No EE instruction trace or breakpoint demonstrates that PC reached `0x8000DA58` at the precise instant upper memory was cleared. The identification of this routine as the actor is therefore **strongly supported but not conclusively timed**.
- The report does not assert that a particular area below `0x00082000` is safe: that space is kernel-reserved/otherwise potentially occupied.
- A change to the clearing start address is *not* proposed as the production solution: such a system-level change may break normal program transitions.
- Guest-owned executable memory after CORE initialization remains to be identified; PINE readback alone cannot prove JIT coherency.

## Reproduction
Local read-only scanner `bios_memclear_audit.py` was run on original BIOS; 3 unit tests passed. The live scanner sampled 130,048 32-bit words via PINE in 3.67 s and matched the same signature exactly once. No game memory modifications.

## Design consequence
Do not retain bootstrap state in the pre-ExecPS2 bootloader's executable region or assume that transient high EE address space is safe. Allocate and own persistent code *after* the kernel's user memory clear, while GT3 CORE is active; the previously identified Arcade i.LINK dispatch remains the natural activation boundary.

## Live target disassembly: confirmed bulk 16-byte store loop

A further cold-boot PINE session obtained 0x180 bytes at EE kernel address `0x8000E3A0` and 0xB0 bytes around the kernel caller. The caller's `jal` targets `0x8000E3A0`. The target has the following original running-kernel words (this dump is from **live kernel memory**, not inferred ROM offsets):

```asm
8000E3A0: 27BDFFE0  addiu sp,sp,-32
8000E3AC: 0C000310  jal 0x80000C40      # obtains limit
8000E3B0: 0080802D  move s0,a0           # preserves clear start
8000E3B4: 0040202D  move a0,v0          # upper limit
8000E3B8: 0204102B  sltu v0,s0,a0
8000E3BC: 1040000A  beqz v0,exit
8000E3C4: 700014A9  PS2 MMI operation (LLVM R5900 decoder unavailable)
8000E3C8: 7E020000  SQ v0,0(s0)         # 128-bit store
8000E3CC: 26100010  addiu s0,s0,16
8000E3D0: 0204102B  sltu v0,s0,a0
8000E3DC: 1440FFFA  bnez v0,loop
8000E3E0: 700014A9  MMI operation in delay slot
```

The 16-byte advancing store loop is direct independent evidence that the callee is a bulk memory-initialization routine, rather than merely a coincidental opcode signature. Some PS2-specific MMI opcodes are not decoded by the generic LLVM MIPS disassembler; the intent of `0x700014A9` needs an R5900-aware decoder before claiming a byte-for-byte value trace. The established call start `0x00082000`, the PS2SDK semantic identification, and the clearing observed live together make the kernel reset path the leading explanation.

**Caution:** A binary disassembly does not show the precise time this routine executed. No runtime kernel modifications were made.
