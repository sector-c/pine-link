.set noreorder
.set noat
.text
.globl cobra_adapter
cobra_adapter:
    lui $t0,0xc7
    addiu $t0,$t0,0x41bc+DELTA
    lui $t1,0xcf
    lw $t1,0x4e1c+DELTA($t1)
    sltiu $t2,$t1,2
    beqz $t2,done
    sll $t1,$t1,3
    ori $t1,$t1,1
    sw $t1,0($t0)
    addiu $t2,$t0,0x1044
    lui $t3,0x4342
    ori $t3,$t3,0x4c31
    sw $t3,0($t2)
    lw $t3,28($t2)
    beqz $t3,done
    lw $t4,32($t2)
    beq $t3,$t4,tx
    nop
    bnez $t4,done
    nop
    sw $t3,32($t2)
tx:
    lw $t3,4($t2)
    lw $t4,8($t2)
    bne $t3,$t4,rx
    lw $t5,0x100c($t0)
    addiu $t5,$t5,-1
    addiu $t4,$t5,-7
    sltiu $t4,$t4,2039
    beqz $t4,rx
    lw $t6,0x1004($t0)
    lui $t7,0x76
    addiu $t7,$t7,-0x4e90+DELTA
    bne $t6,$t7,rx
    addiu $t7,$t0,4
    sw $t5,12($t2)
    addiu $t5,$t5,3
    srl $t5,$t5,2
1:  lw $t4,0($t6)
    sw $t4,0($t7)
    addiu $t6,$t6,4
    addiu $t5,$t5,-1
    bnez $t5,1b
    addiu $t7,$t7,4
    sync
    addiu $t3,$t3,1
    sw $t3,4($t2)
rx:
    lw $t3,16($t2)
    lw $t4,20($t2)
    beq $t3,$t4,done
    lw $t5,24($t2)
    addiu $t4,$t5,-8
    sltiu $t4,$t4,2039
    beqz $t4,done
    lw $t6,0x1008($t0)
    lui $t7,0x76
    addiu $t7,$t7,-0x5690+DELTA
    bne $t6,$t7,done
    addiu $t7,$t0,0x804
    addiu $t5,$t5,3
    srl $t5,$t5,2
2:  lw $t4,0($t7)
    sw $t4,0($t6)
    addiu $t7,$t7,4
    addiu $t5,$t5,-1
    bnez $t5,2b
    addiu $t6,$t6,4
    ori $t1,$t1,0x60
    sw $t1,0($t0)
    sync
    sw $t3,20($t2)
done:
    jr $ra
    nop
