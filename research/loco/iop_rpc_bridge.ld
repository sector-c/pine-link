/* SPDX-License-Identifier: GPL-3.0-only
 * RESEARCH-ONLY placeholder origin __ORIGIN__ is supplied by offline builder.
 * This script does not reserve IOP RAM in a live emulator.
 */
OUTPUT_ARCH(mips)
ENTRY(pine_tx_rpc)
SECTIONS
{
    . = __ORIGIN__;
    .text : { *(.text*) }
    . = ALIGN(16);
    .rodata : { *(.rodata*) }
    . = ALIGN(16);
    .data : { *(.data*) *(.sdata*) }
    . = ALIGN(16);
    .bss (NOLOAD) : { *(.sbss*) *(.bss*) *(COMMON) }
    /DISCARD/ : { *(.pdr) *(.reginfo) *(.MIPS.abiflags) *(.comment) *(.note*) }
}
