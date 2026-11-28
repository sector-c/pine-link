/* GT3 US 1.10 disposable relocated adapter ABI/lifecycle probe.
 * NOT a production installer. Research stage only.
 * One EE instruction at 0x0026C3AC is temporarily replaced by J stage0;
 * its delay slot is the original sd $ra,0x10($sp). Replay the skipped
 * sd $s0,0($sp) before resuming the original malloc at 0x0026C3B4.
 * The temporary driver frame buffer is NOT exclusively owned. Use only on
 * isolated stock PCSX2 instances and restore all writes before shutdown.
 * Executed under EE interpreter and EE recompiler, but not JIT-coherency
 * qualified for already-compiled blocks or production hot installation.
 */
.set noreorder
.set noat
.text
.globl stage0
stage0:
    sd $16, 0($29)
    addiu $29,$29,-0x180
    sd $1, 32($29)
    sd $2, 40($29)
    sd $3, 48($29)
    sd $4, 56($29)
    sd $5, 64($29)
    sd $6, 72($29)
    sd $7, 80($29)
    sd $8, 88($29)
    sd $9, 96($29)
    sd $10, 104($29)
    sd $11, 112($29)
    sd $12, 120($29)
    sd $13, 128($29)
    sd $14, 136($29)
    sd $15, 144($29)
    sd $16, 152($29)
    sd $17, 160($29)
    sd $18, 168($29)
    sd $19, 176($29)
    sd $20, 184($29)
    sd $21, 192($29)
    sd $22, 200($29)
    sd $23, 208($29)
    sd $24, 216($29)
    sd $25, 224($29)
    sd $28, 248($29)
    sd $30, 264($29)
    sd $31, 272($29)
    mfhi $8
    mflo $9
    sd $8, 0x140($29)
    sd $9, 0x148($29)
    lui $12, 0x0049
    ori $12,$12,0xf000
    lw $13, 0($12)
    bne $13,$0,maybe_free
    nop
    addiu $13,$0,1
    sw $13,0($12)
    addiu $4,$0,64
    lui $5,0x0000
    ori $5,$5,0x8000
    jal 0x0026c428
    nop
    lui $12, 0x0049
    ori $12,$12,0xf000
    sw $2,4($12)
    beq $2,$0,allocation_fail
    nop
    andi $13,$2,63
    bne $13,$0,allocation_fail
    nop
    addiu $13,$0,2
    sw $13,0($12)
    b finished
    nop
allocation_fail:
    addiu $13,$0,5
    sw $13,0($12)
    b finished
    nop
maybe_free:
    addiu $14,$0,7
    beq $13,$14,execute_allocated
    nop
    addiu $14,$0,3
    bne $13,$14,finished
    nop
    addiu $13,$0,6
    sw $13,0($12)
    lw $5,4($12)
    beq $5,$0,allocation_fail
    nop
    lui $4,0x004a
    ori $4,$4,0x9ec0
    jal 0x0026ad88
    nop
    lui $12,0x0049
    ori $12,$12,0xf000
    addiu $13,$0,4
    sw $13,0($12)
    b finished
    nop
execute_allocated:
    addiu $13,$0,9
    sw $13,0($12)
    lw $25,4($12)
    addiu $25,$25,0x800      /* harness inside native-owned code page */
    beq $25,$0,allocation_fail
    nop
    jalr $25
    nop
    lui $12,0x0049
    ori $12,$12,0xf000
    addiu $13,$0,8
    sw $13,0($12)
    /* Free immediately on return: GT3 may not call malloc again at title. */
    lw $5,4($12)
    /* Capture actual allocator chain immediately around free, before the
     * original malloc resumes and can instantly reuse the same memory. */
    addiu $13,$5,-16
    lw $14,0($13)
    sw $14,0x14($12)
    lw $15,4($13)
    sw $15,0x18($12)
    beq $14,$0,stage0_prev_skip
    nop
    lw $8,4($14)
    sw $8,0x1c($12)
    lw $8,8($14)
    sw $8,0x20($12)
    lw $8,12($14)
    sw $8,0x24($12)
stage0_prev_skip:
    lui $4,0x004a
    ori $4,$4,0x9ec0
    jal 0x0026ad88
    nop
    lui $12,0x0049
    ori $12,$12,0xf000
    lw $14,0x14($12)
    beq $14,$0,stage0_after_skip
    nop
    lw $8,4($14)
    sw $8,0x28($12)
    lw $8,8($14)
    sw $8,0x2c($12)
    lw $8,12($14)
    sw $8,0x30($12)
stage0_after_skip:
    addiu $13,$0,4
    sw $13,0($12)
    b finished
    nop
finished:
    lui $12,0x0049
    ori $12,$12,0xf000
    lw $13,12($12)
    addiu $13,$13,1
    sw $13,12($12)
    ld $8,0x140($29)
    ld $9,0x148($29)
    mthi $8
    mtlo $9
    ld $1, 32($29)
    ld $2, 40($29)
    ld $3, 48($29)
    ld $4, 56($29)
    ld $5, 64($29)
    ld $6, 72($29)
    ld $7, 80($29)
    ld $8, 88($29)
    ld $9, 96($29)
    ld $10, 104($29)
    ld $11, 112($29)
    ld $12, 120($29)
    ld $13, 128($29)
    ld $14, 136($29)
    ld $15, 144($29)
    ld $16, 152($29)
    ld $17, 160($29)
    ld $18, 168($29)
    ld $19, 176($29)
    ld $20, 184($29)
    ld $21, 192($29)
    ld $22, 200($29)
    ld $23, 208($29)
    ld $24, 216($29)
    ld $25, 224($29)
    ld $28, 248($29)
    ld $30, 264($29)
    ld $31, 272($29)
    addiu $29,$29,0x180
    j 0x0026c3b4
    nop
    .org 0x2c0
.globl stage0_state
stage0_state:
    .word 0
    .word 0
    .word 0
    .word 0
    .word 0x47543341
    .org 0x400
