/* Experimental, offline-only GT3 USA v1.10 late allocator bootstrap.
 * PINE-delivered only after verifying stock CORE identity and both empty caves.
 * NOT a production hook, and does NOT install the networking adapter.
 *
 * Called by a JAL at original i.LINK dispatch 0x001152cc, with original
 * delay slot (move a0,s0) intact. The original return address is exactly
 * 0x001152d4. The original runILink function is 0x00114fc0.
 *
 * Two after-return CORE gaps contain 7 and 8 words respectively. The final
 * word of the first gap is data only and never executed. No 1 KiB borrowed
 * frame buffer or hardcoded heap allocation is used.
 */
.set noreorder
.set noat
.section .late_gate_head,"ax",@progbits
.globl late_gate_head
late_gate_head:
    lui $8,0x0028
    lw $9,0x583c($8)
    bne $9,$0,late_gate_resume
    ori $4,$0,64
    j late_gate_body
    ori $5,$0,0x8000
.globl late_gate_pointer
late_gate_pointer:
    .word 0

.section .late_gate_body,"ax",@progbits
.globl late_gate_body
late_gate_body:
    jal 0x0026c428
    nop
    /* memalign may overwrite caller-saved t0, so reload mailbox base. */
    lui $8,0x0028
    sw $2,0x583c($8)
.globl late_gate_resume
late_gate_resume:
    lui $31,0x0011
    ori $31,$31,0x52d4
    j 0x00114fc0
    move $4,$16
