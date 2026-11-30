/* Experimental GT3 USA 1.10, already registered native PFWE only.
 * Built separately from the working adapter. Guest-owned queue exclusion,
 * NOT a host installation barrier. A real test must independently qualify
 * the original native functions and use existing disposable containment.
 * This does not establish exclusive access against external PINE writes,
 * VM reset, savestate load, or executable staging/cache hazards. */
#if !GT3_COOPERATIVE_STOP || !GT3_EXPERIMENTAL_PFWE_HANDOFF
#error experimental PFWE handoff requires cooperative worker
#endif
.set noreorder
.set noat
.text
.globl pfwe_handoff_once, pfwe_handoff_wait
/* Returns 1 transferred, 0 queue busy, -1 unexpected native state.
 * The caller is the normal EE worker thread. The original SIF queue pop
 * uses the same interrupt-exclusion helpers. No scheduling calls between
 * entry and exit; restore the prior interrupt state. */
pfwe_handoff_once:
    addiu $29,$29,-48
    sd $31,32($29)
    sd $16,16($29)
    jal 0x0028d6a0
    nop
    /* DIntr returns 0 if EIE was already off; never enable it in that case. */
    addiu $16,$0,-1
    addiu $8,$0,1
    bne $2,$8,pfwe_handoff_return
    nop
    lui $8,0x004a
    ori $8,$8,0xb140
    lw $9,0($8)
    lui $10,0xac1d
    ori $10,$10,0xcafe
    bne $9,$10,pfwe_handoff_leave
    nop
    lw $9,0x120($8)
    lui $10,0xdead
    ori $10,$10,0xbeaf
    bne $9,$10,pfwe_handoff_leave
    nop
    lw $9,0x024($8)
    lui $10,0x4557
    ori $10,$10,0x4650
    bne $9,$10,pfwe_handoff_leave
    nop
    lw $9,0x028($8)
    lui $10,0x0026
    ori $10,$10,0xe5c0
    bne $9,$10,pfwe_handoff_leave
    nop
    lw $9,0x004($8)
    lui $10,0x004a
    ori $10,$10,0xaf40
    bne $9,$10,pfwe_handoff_leave
    nop
    lw $9,0x02c($8)
    bne $9,$10,pfwe_handoff_leave
    nop
    lw $9,0x064($8)
    addiu $10,$8,0x00c
    bne $9,$10,pfwe_handoff_leave
    nop
    lw $9,0x014($8)
    addiu $10,$8,0x024
    bne $9,$10,pfwe_handoff_leave
    nop
    /* The native PFWE registration must be the sole server in this queue. */
    lw $9,0x05c($8)
    bne $9,$0,pfwe_handoff_leave
    nop
    lw $9,0x00c($8)
    blez $9,pfwe_handoff_leave
    nop
    lw $9,0x08c($8)
    beq $9,$0,pfwe_handoff_leave
    nop
    lw $9,0x0b4($8)
    beq $9,$0,pfwe_handoff_leave
    nop
    /* Queue active stays set through the full native request, even after
     * callback return. The pending head, not the stale tail, defines empty. */
    move $16,$0
    lw $9,0x010($8)
    bne $9,$0,pfwe_handoff_leave
    nop
    lw $9,0x018($8)
    bne $9,$0,pfwe_handoff_leave
    nop
    lw $9,0x068($8)
    bne $9,$0,pfwe_handoff_leave
    nop
    lw $9,0x090($8)
    bne $9,$0,pfwe_handoff_leave
    nop
    la $10,native_ignore
    sw $10,0x028($8)
    sync
    lw $9,0x028($8)
    addiu $16,$0,-1
    bne $9,$10,pfwe_handoff_leave
    nop
    addiu $16,$0,1
pfwe_handoff_leave:
    jal 0x0028d6e8
    nop
pfwe_handoff_return:
    move $2,$16
    ld $16,16($29)
    ld $31,32($29)
    jr $31
    addiu $29,$29,48
/* Separate bounded wait; no callbacks or readiness until transfer succeeds.
 * +b1c guest-owned proof: 0 untouched, 2 waiting, 1 transferred, 4 fault.
 * Busy attempts yield outside the interrupt-excluded section. */
pfwe_handoff_wait:
    addiu $29,$29,-48
    sd $31,32($29)
    sd $16,16($29)
    addiu $16,$0,120
    load_mailbox $12
    addiu $13,$0,2
    sw $13,0xb1c($12)
    sync
pfwe_handoff_retry:
    load_mailbox $12
    lw $13,0xb0c($12)
    bne $13,$0,pfwe_handoff_failed
    nop
    jal pfwe_handoff_once
    nop
    bgtz $2,pfwe_handoff_done
    nop
    bltz $2,pfwe_handoff_failed
    nop
    addiu $16,$16,-1
    beq $16,$0,pfwe_handoff_failed
    nop
    jal 0x00269ba0
    nop
    b pfwe_handoff_retry
    nop
pfwe_handoff_failed:
    load_mailbox $12
    addiu $13,$0,4
    sw $13,0xb1c($12)
    sync
    b pfwe_handoff_wait_return
    move $2,$0
pfwe_handoff_done:
    load_mailbox $12
    addiu $13,$0,1
    sw $13,0xb1c($12)
    sync
    addiu $2,$0,1
pfwe_handoff_wait_return:
    ld $16,16($29)
    ld $31,32($29)
    jr $31
    addiu $29,$29,48

/* Preserve the existing late-entry audited extent and final alignment. */
.balign 16
