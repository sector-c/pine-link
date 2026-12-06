/* Local cold-boot TC4 research shim. No native list or transport flag writes. */
.set noreorder
.set noat
.set mips3
.text
.globl handoff
handoff:
    bne $6,$0,invalid
    nop
    bne $11,$0,invalid
    nop
    bne $7,$9,invalid
    nop
    addiu $2,$4,0x40
    bne $2,$7,invalid
    nop
    lui $2,0xc2
    ori $3,$2,0x1080
    beq $4,$3,valid_context
    ori $3,$2,0x18c0
    beq $4,$3,valid_context
    ori $3,$2,0x2100
    bne $4,$3,invalid
    nop
valid_context:
    or $2,$8,$10
    andi $2,$2,0x3f
    bne $2,$0,invalid
    sltiu $2,$8,0x741
    beq $2,$0,invalid
    sltiu $2,$10,0x741
    beq $2,$0,invalid
    nop
    addiu $29,$29,-0x60
    sd $31,0x50($29)
    sd $16,0x40($29)
    sd $17,0x30($29)
    sd $18,0x20($29)
    sd $19,0x10($29)
    sd $20,0($29)
    move $16,$4
    move $17,$5
    move $18,$8
    move $19,$10
    /* The context's own native semaphore serializes this lane. */
    lw $4,0x28($16)
    .word 0x0c043568 /* WaitSema */
    nop
    bltz $2,exit
    nop
    addiu $20,$16,0x7c0 /* buffer+0x780; outside all qualified RPC envelopes */
    lw $2,24($20)
    bne $2,$0,locked_error
    nop
    lw $2,0($20)
    lw $3,4($20)
    bne $2,$3,locked_error
    addiu $2,$2,1
    beq $2,$0,locked_error
    nop
    sw $17,8($20)
    sw $18,12($20)
    sw $19,16($20)
    sw $0,20($20)
    sync
    sw $2,0($20) /* request sequence is published last */
    move $17,$2
    addiu $18,$0,30000
wait_reply:
    lw $2,4($20)
    beq $2,$17,done
    nop
    addiu $18,$18,-1
    beq $18,$0,locked_error
    nop
    .word 0x0c043976 /* native timed sleep */
    addiu $4,$0,1000
    b wait_reply
    nop
done:
    sync
    lw $19,20($20)
    b unlock
    nop
locked_error:
    addiu $19,$0,-1
    sw $19,24($20)
    sync
unlock:
    lw $4,0x28($16)
    .word 0x0c043560 /* SignalSema */
    nop
    move $2,$19
exit:
    ld $31,0x50($29)
    ld $16,0x40($29)
    ld $17,0x30($29)
    ld $18,0x20($29)
    ld $19,0x10($29)
    ld $20,0($29)
    jr $31
    addiu $29,$29,0x60
invalid:
    jr $31
    addiu $2,$0,-1
