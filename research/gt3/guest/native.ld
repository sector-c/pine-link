ENTRY(native_bind)
PHDRS { code PT_LOAD FLAGS(5); }
SECTIONS {
 . = 0x004c0000; .text : { *(.text*) } :code
 /DISCARD/ : { *(.MIPS.abiflags) *(.reginfo) *(.pdr) *(.comment) *(.got*) }
}
