ENTRY(stage0)
PHDRS { code PT_LOAD FLAGS(5); }
SECTIONS {
  . = 0x0049ED40;
  .text : { *(.text*) } :code
  /DISCARD/ : { *(.MIPS.abiflags) *(.reginfo) *(.pdr) *(.comment) *(.got*) }
}
