/* DYNAMIC offline candidate, one-shot original-site writes. No live staging or boot patch. The generated table is
 * sourced from the audited late-PFIM manifest, not an independent patch list.
 * Entry is a tail target of the proposed CORE gate, not a normal host call.
 * STATUS=2 means writes/readback/cache requests completed, NOT JIT proof.
 * The owned host must retire/dispose on any other terminal state.
 */
#include "dynamic_guest_constants.inc"
.set noreorder
.set noat
.text
.globl candidate_transaction
candidate_transaction:
    addiu $29,$29,-0x60
    sd $31,0x50($29)
    sd $16,0x20($29)
    sd $17,0x28($29)
    sd $18,0x30($29)
    sd $19,0x38($29)
    sd $4,0($29)
    sd $5,8($29)
    sd $6,0x10($29)
    sd $7,0x18($29)
    lui $16,GT3_STATUS_HI
    ori $16,$16,GT3_STATUS_LO
    lw $8,-4($16)
    lui $9,GT3_ENTRY_HI
    ori $9,$9,GT3_ENTRY_LO
    bne $8,$9,transaction_fault
    nop
    /* The original already-executed binding site must stay original. */
    lui $8,0x0010
    lw $8,0x2ac8($8)
    lui $9,0x0c09
    ori $9,$9,0xb94c
    bne $8,$9,transaction_fault
    nop
    lw $8,0($16)
    addiu $19,$0,2
    beq $8,$19,verify_proposed
    nop
    bne $8,$0,transaction_fault
    nop
    addiu $19,$0,1
    sw $19,0($16)
    sync
    /* Admission at the original initialized, unconnected driver boundary. */
    lui $8,0x0035
    lw $9,0x2cb4($8)
    bne $9,$0,transaction_fault
    nop
    lw $9,0x2cb8($8)
    beq $9,$0,transaction_fault
    nop
    lw $9,0x2cc0($8)
    bne $9,$0,transaction_fault
    nop
    lui $8,0x004a
    ori $8,$8,0xb238
    lw $9,0($8)
    bne $9,$0,transaction_fault
    nop
    lw $9,4($8)
    bne $9,$0,transaction_fault
    nop
    /* Entire original inventory must match before any original-site write. */
    la $17,transaction_rows
    addiu $18,$0,13
verify_original:
    lw $8,0($17)
    lw $9,4($17)
    lw $10,0($8)
    bne $9,$10,transaction_fault
    nop
    addiu $18,$18,-1
    bne $18,$0,verify_original
    addiu $17,$17,12
    la $17,transaction_rows
    addiu $18,$0,13
write_proposed:
    lw $11,0($16)
    bne $11,$19,transaction_fault
    nop
    lw $8,0($17)
    lw $9,4($17)
    lw $10,0($8)
    bne $9,$10,transaction_fault
    nop
    lw $9,8($17)
    sw $9,0($8)
    addiu $18,$18,-1
    bne $18,$0,write_proposed
    addiu $17,$17,12
    sync
    /* Original CORE calls this veneer with modes 0 and 2 in succession.
     * Calling it is not proof of PCSX2 recompiler invalidation. */
    jal 0x00285ee0
    addiu $4,$0,0
    jal 0x00285ee0
    addiu $4,$0,2
    sync
verify_proposed:
    la $17,transaction_rows
    addiu $18,$0,13
verify_proposed_loop:
    lw $8,0($17)
    lw $9,8($17)
    lw $10,0($8)
    bne $9,$10,transaction_fault
    nop
    addiu $18,$18,-1
    bne $18,$0,verify_proposed_loop
    addiu $17,$17,12
    /* Recheck the activation pointer and preserved binding before publishing. */
    lw $8,-4($16)
    lui $9,GT3_ENTRY_HI
    ori $9,$9,GT3_ENTRY_LO
    bne $8,$9,transaction_fault
    nop
    lui $8,0x0010
    lw $8,0x2ac8($8)
    lui $9,0x0c09
    ori $9,$9,0xb94c
    bne $8,$9,transaction_fault
    nop
    lw $8,0($16)
    bne $8,$19,transaction_fault
    nop
    addiu $8,$0,2
    beq $19,$8,resume_stock
    nop
    sync
    sw $8,0($16)
    sync
resume_stock:
    ld $4,0($29)
    ld $5,8($29)
    ld $6,0x10($29)
    ld $7,0x18($29)
    ld $16,0x20($29)
    ld $17,0x28($29)
    ld $18,0x30($29)
    ld $19,0x38($29)
    ld $31,0x50($29)
    j 0x00114fc0
    addiu $29,$29,0x60
transaction_fault:
    addiu $8,$0,3
    sw $8,0($16)
    sync
fault_wait:
    /* No stock continuation after an uncertain/partial transaction. */
    b fault_wait
    nop
.align 2
transaction_rows:
.include "transaction_rows.inc"
