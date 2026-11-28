ENTRY(native_bind)
PHDRS { code PT_LOAD FLAGS(5); }
SECTIONS {
 . = DEFINED(GUEST_BASE) ? GUEST_BASE : 0x004c0000; .text : { *(.text*) } :code
 /DISCARD/ : { *(.MIPS.abiflags) *(.reginfo) *(.pdr) *(.comment) *(.got*) }
}
