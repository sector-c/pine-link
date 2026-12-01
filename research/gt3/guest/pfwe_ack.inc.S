/* Separate disposable experiment: generation-bound STATUS acknowledgements.
 * Host: a0c sequence, a5c generation; guest: b18 generation (published by
 * worker), b20 last returned sequence, b24 returned generation, b28 fault.
 * Zero-initialized fresh arena only. Not a save-state/reset epoch or a safe
 * installation boundary. No reuse after a fault or sequence exhaustion. */
#if GT3_EXPERIMENTAL_PFWE_ACK
#if !GT3_EXPERIMENTAL_PFWE_HANDOFF || !GT3_COOPERATIVE_STOP
#error acknowledgement experiment requires synchronized handoff
#endif
.set noreorder
.set noat
.text
.globl pfwe_ack_pump
pfwe_ack_pump:
    load_mailbox $12
    lw $13,0xb28($12)
    bne $13,$0,pfwe_ack_idle
    nop
    lw $13,0xa00($12)
    beq $13,$0,pfwe_ack_idle
    nop
    addiu $14,$0,1
    bne $13,$14,pfwe_ack_fault
    nop
    sync
    lui $14,GT3_GENERATION_HI
    ori $14,$14,GT3_GENERATION_LO
    lw $13,0xb18($12)
    bne $13,$14,pfwe_ack_fault
    nop
    lw $13,0xa5c($12)
    bne $13,$14,pfwe_ack_fault
    nop
    lw $13,0xb20($12)
    addiu $13,$13,1
    beq $13,$0,pfwe_ack_fault
    nop
    lw $15,0xa0c($12)
    bne $13,$15,pfwe_ack_fault
    nop
    /* Only STATUS is qualified in this experimental ABI. */
    lw $13,0xa04($12)
    addiu $14,$0,-1
    bne $13,$14,pfwe_ack_fault
    nop
    lw $13,0xa08($12)
    addiu $14,$0,76
    bne $13,$14,pfwe_ack_fault
    nop
    addiu $29,$29,-48
    sd $31,32($29)
    sw $15,24($29)
    move $25,$4
    addiu $4,$0,-1
    addiu $5,$12,0xa10
    addiu $6,$0,76
    jalr $25
    nop
    load_mailbox $12
    lw $15,24($29)
    ld $31,32($29)
    addiu $29,$29,48
    /* Ack only after native handler returns. Recheck identity before
     * publishing; if uncertain, never retry this callback. */
    lui $14,GT3_GENERATION_HI
    ori $14,$14,GT3_GENERATION_LO
    lw $13,0xb18($12)
    bne $13,$14,pfwe_ack_fault
    nop
    lw $13,0xa5c($12)
    bne $13,$14,pfwe_ack_fault
    nop
    lw $13,0xa0c($12)
    bne $13,$15,pfwe_ack_fault
    nop
    lw $13,0xa00($12)
    addiu $8,$0,1
    bne $13,$8,pfwe_ack_fault
    nop
    sw $14,0xb24($12)
    sync
    sw $15,0xb20($12)
    sync
    sw $0,0xa00($12)
    sync
    jr $31
    addiu $2,$0,1
pfwe_ack_fault:
    addiu $13,$0,4
    sw $13,0xb28($12)
    sw $13,0xb04($12)
    sync
pfwe_ack_idle:
    jr $31
    move $2,$0
.balign 16
#endif
