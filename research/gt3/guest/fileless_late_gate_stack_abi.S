/* Research-only four-span late allocator gate for original GT3 USA 1.10.
 * Unlike v2, preserves the original runILink's a1 across memalign.
 * All spans are original CORE after-return padding, not provably owned
 * allocation storage. Host must check exact original game / no concurrent UI.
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
    addiu $29,$29,-16
    sd $5,0($29)     /* preserve original a1 from GT3 caller */
    jal 0x0026c428
    ori $5,$0,0x8000 /* native GT3 memalign size */
    ld $5,0($29)     /* restore full original 64-bit a1 */
    addiu $29,$29,16
    j late_alloc_return
    nop

.section .late_return,"ax",@progbits
.globl late_alloc_return
late_alloc_return:
    lui $8,0x0028
    sw $2,0x583c($8) /* publish valid native allocation only after return */
    lui $31,0x0011
    ori $31,$31,0x52d4
    j 0x00114fc0
    move $4,$16

.section .late_ready,"ax",@progbits
.globl late_ready_gate
late_ready_gate:
    lui $8,0x0031
    lw $8,-0x7edc($8)
    addiu $25,$25,0x700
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
