/* Offline retained-ownership candidate. Fault requires whole-session disposal. */
.set noreorder
.set noat
.set mips3
.text
.globl cobra_handoff_retained
#ifdef CBR_JP
#define TX_CTX 0x3280
#define RX_CTX 0x3b00
#define MB_LO 0x9e00
#define WAIT 0x0c05dc78
#define SIGNAL 0x0c05dc70
#define SLEEP 0x0c05e086
#else
#define TX_CTX 0x3080
#define RX_CTX 0x3900
#define MB_LO 0x9c80
#define WAIT 0x0c05dc28
#define SIGNAL 0x0c05dc20
#define SLEEP 0x0c05e036
#endif
cobra_handoff_retained:
    bne $6,$0,invalid
    nop
    bne $11,$0,invalid
    lw $2,0($29)
    bne $2,$0,invalid
    nop
    addiu $2,$4,64
    bne $2,$7,invalid
    nop
    bne $7,$9,invalid
    or $2,$8,$10
    andi $2,$2,63
    bne $2,$0,invalid
    sltiu $2,$8,0x841
    beq $2,$0,invalid
    sltiu $2,$10,0x841
    beq $2,$0,invalid
    nop
    beq $10,$0,invalid
    lui $2,0xc7
    ori $3,$2,TX_CTX
    beq $4,$3,tx
    ori $3,$2,RX_CTX
    bne $4,$3,invalid
    addiu $3,$0,64
    b selected
    nop
tx:
    move $3,$0
selected:
    lui $2,0x25
    ori $2,$2,MB_LO
    addu $3,$3,$2
    lw $2,0x10($4)
    lui $1,0x8000
    ori $1,$1,0x1201
    bne $2,$1,invalid
    lw $2,0x30($4)
    addiu $1,$0,0x840
    bne $2,$1,invalid
    lw $2,0x28($4)
    bltz $2,invalid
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
    move $20,$3
    .word WAIT
    move $4,$2
    bltz $2,exit
    nop
    lw $2,24($20)
    bne $2,$0,retain_fault
    lw $2,0($20)
    lw $3,4($20)
    bne $2,$3,retain_fault
    addiu $2,$2,1
    beq $2,$0,retain_fault
    nop
    sw $17,8($20)
    sw $18,12($20)
    sw $19,16($20)
    sw $0,20($20)
    sync
    sw $2,0($20)
    move $17,$2
    addiu $18,$0,30000
poll:
    lw $2,4($20)
    beq $2,$17,done
    nop
    addiu $18,$18,-1
    beq $18,$0,retain_fault
    nop
    .word SLEEP
    addiu $4,$0,1000
    bltz $2,retain_fault
    nop
    b poll
    nop
done:
    sync
    lw $19,20($20)
    b unlock
    nop
retain_fault:
    addiu $2,$0,-1
    sw $2,24($20)
    sync
retained:
    .word SLEEP
    addiu $4,$0,1000
    b retained
    nop
unlock:
    lw $4,0x28($16)
    .word SIGNAL
    nop
    bltz $2,signal_error
    nop
    b exit
    move $2,$19
signal_error:
    b retain_fault
    nop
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
