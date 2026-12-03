/* Research-only fileless late native-allocator CORE gate.
 * v3 fixes stock runILink ABI: original caller at 0x001152C8 loads a1 from
 * GP-relative data BEFORE invoking JAL 0x001152CC. The native memalign call
 * overwrites a1, so stock continuation MUST reload that original argument.
 * Gate stores native pointer and installer-ready pointer in separate words.
 * All four original CORE padding spans must pass exact original admission.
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
    j late_stock_resume
    move $4,$16
    nop
    nop

.section .late_ready,"ax",@progbits
.globl late_ready_gate
late_ready_gate:
    lui $8,0x0031
    lw $8,-0x7edc($8)    /* 0x00308124: independently armed entry */
    addiu $25,$25,0x700  /* guest installer expected at pointer+0x700 */
    bne $8,$25,late_stock_fallback
    nop
    jr $8
    move $4,$16
.globl late_stock_fallback
late_stock_fallback:
    j late_stock_resume
    move $4,$16
.globl late_ready_pointer
late_ready_pointer:
    .word 0

.section .late_resume,"ax",@progbits
.globl late_stock_resume
late_stock_resume:
    lui $31,0x0011
    ori $31,$31,0x52d4  /* original JAL return address */
    j 0x00114fc0          /* stock runILink */
    lw $5,-0x6a2c($28)   /* replay original lw a1,-0x6a2c(gp) */
    nop
    nop
