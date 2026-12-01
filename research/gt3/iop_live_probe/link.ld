OUTPUT_ARCH(mips)
ENTRY(_start)
SECTIONS {
 . = 0;
 .text : { *(.text .text.*) }
 .rodata : ALIGN(16) { *(.rodata .rodata.*) }
 .data : ALIGN(16) { *(.data .data.*) }
 .got : ALIGN(16) { *(.got .got.*) }
 .bss : ALIGN(16) { *(.bss .bss.* COMMON) }
 /DISCARD/ : { *(.reginfo .comment .note.* .MIPS.abiflags .gnu.attributes .eh_frame .mdebug.* .pdr) }
}
