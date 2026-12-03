/* Research-only three-span late allocator gate.
 * PINE injects into exact original after-return CORE padding, no pnach.
 * The native returned pointer is DATA, NEVER a jump target. Only a distinct,
 * zero-initialized ready word can activate the previously uploaded installer.
 * Original JAL at 0x001152cc preserves its move a0,s0 delay slot.
 * All spans are game CORE padding, not formally owned executable storage.
 */
.set noreorder
.set noat
.section .late_head,"ax",@progbits
.globl late_head
late_head:
    lui $8,0x0028
    lw $25,0x583c($8)
    beq $25,$0,late_alloc_body
    ori $4,$0,64
    j late_ready_gate
    nop
.globl native_pointer
native_pointer:
    .word 0

.section .late_body,"ax",@progbits
.globl late_alloc_body
late_alloc_body:
    jal 0x0026c428
    ori $5,$0,0x8000
    lui $8,0x0028
    sw $2,0x583c($8)
    lui $31,0x0011
    ori $31,$31,0x52d4
    j 0x00114fc0
    move $4,$16

.section .late_ready,"ax",@progbits
.globl late_ready_gate
late_ready_gate:
    /* t9 still holds the actual GT3 allocator return pointer from head. */
    lui $8,0x0031
    lw $8,-0x7edc($8)  /* 0x00308124: independently armed entry */
    addiu $25,$25,0x700 /* candidate installer address relative to allocation */
    bne $8,$25,late_stock_fallback
    nop
    jr $8
    move $4,$16
.globl late_stock_fallback
late_stock_fallback:
    j 0x00114fc0
    move $4,$16
.globl late_ready_pointer
late_ready_pointer:
    .word 0
