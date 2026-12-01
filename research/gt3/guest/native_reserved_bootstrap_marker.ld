ENTRY(stage0)
PHDRS { code PT_LOAD FLAGS(5); }
SECTIONS {
  . = BOOT_BASE;
  .text : { *(.text*) } :code
  /DISCARD/ : { *(.MIPS.abiflags) *(.reginfo) *(.pdr) *(.comment) *(.got*) }
}
