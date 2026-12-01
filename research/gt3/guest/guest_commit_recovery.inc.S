#ifndef GT3_INJECT_HOLD_AFTER
#define GT3_INJECT_HOLD_AFTER -1
#endif
/* GT3 research-only guest-owned 14-hook commit.  Entry called only once by
 * the original game malloc interception while the EE executing context is
 * held in the isolated disposal harness. Never a non-owned installer. */
.set noreorder
.set noat
.text
.balign 16
.globl guest_commit_once,guest_commit_table
guest_commit_once:
    addiu $29,$29,-112
    sd $31,96($29)
    sd $16,16($29)
    sd $17,24($29)
    sd $18,32($29)
    sd $19,40($29)
    sd $20,48($29)
    sd $21,56($29)
    sd $22,64($29)
    sd $23,72($29)
    /* The routine is linked at the actual native memalign pointer. */
    la $16,guest_commit_table
    addiu $17,$0,14
    /* Ensure the original native heap owns this loaded arena. */
    load_mailbox $18
    addiu $18,$18,-0x1000
    lw $8,-8($18)
    addiu $9,$0,-1
    bne $8,$9,guest_commit_abort
    nop
    lw $8,-4($18)
    bne $8,$9,guest_commit_abort
    nop
    /* Full checksum of the previously verified original 2736-byte adapter
     * prefix.  No hook may change before this check has completed. */
    move $8,$18
    lui $9,GT3_COMMIT_HASH_HI
    ori $9,$9,GT3_COMMIT_HASH_LO
    lui $10,0x811c
    ori $10,$10,0x9dc5
    lui $11,0x0100
    ori $11,$11,0x0193
    addiu $12,$0,GT3_COMMIT_BYTES
hash_loop:
    lbu $13,0($8)
    xor $10,$10,$13
    multu $10,$11
    mflo $10
    addiu $8,$8,1
    addiu $12,$12,-1
    bne $12,$0,hash_loop
    nop
    bne $10,$9,guest_commit_abort
    nop
    /* GT3's registered SIF PFWE handler must still be original. */
    lui $19,0x004a
    ori $19,$19,0xb140
    lw $8,0($19)
    lui $9,0xac1d
    ori $9,$9,0xcafe
    bne $8,$9,guest_commit_abort
    nop
    lw $8,0x120($19)
    lui $9,0xdead
    ori $9,$9,0xbeaf
    bne $8,$9,guest_commit_abort
    nop
    lw $8,0x028($19)
    lui $9,0x0026
    ori $9,$9,0xe5c0
    bne $8,$9,guest_commit_abort
    nop
    /* Before first hook, reject native queue activity or RPC in flight. */
    lw $8,0x010($19)
    bne $8,$0,guest_commit_abort
    nop
    lw $8,0x018($19)
    bne $8,$0,guest_commit_abort
    nop
    lw $8,0x068($19)
    bne $8,$0,guest_commit_abort
    nop
    lw $8,0x090($19)
    bne $8,$0,guest_commit_abort
    nop
    /* Guest-side interrupt-exclusion boundary; no host PINE compare/write
     * races during the following original-hook validation and commit. */
    jal 0x0028d6a0
    nop
    addiu $9,$0,1
    bne $2,$9,guest_commit_abort
    nop
    move $20,$16
    addiu $21,$0,14
verify_hook_loop:
    lw $8,0($20)
    lw $9,4($20)
    lw $10,0($8)
    bne $10,$9,guest_commit_release_abort
    nop
    addiu $20,$20,12
    addiu $21,$21,-1
    bne $21,$0,verify_hook_loop
    nop
    /* Repeat the SIF queue checks under the guest execution boundary. */
    lw $8,0x028($19)
    lui $9,0x0026
    ori $9,$9,0xe5c0
    bne $8,$9,guest_commit_release_abort
    nop
    lw $8,0x010($19)
    bne $8,$0,guest_commit_release_abort
    nop
    lw $8,0x018($19)
    bne $8,$0,guest_commit_release_abort
    nop
    lw $8,0x068($19)
    bne $8,$0,guest_commit_release_abort
    nop
    lw $8,0x090($19)
    bne $8,$0,guest_commit_release_abort
    nop
    /* The first 13 sites are redirected, then the 14th only after all
     * writes are complete. No guest instruction can run in between on EE. */
    move $20,$16
    addiu $21,$0,14
#if GT3_INJECT_HOLD_AFTER == 0
    b guest_hold_for_recovery
    nop
#endif
write_hook_loop:
    lw $8,0($20)
    lw $9,8($20)
    sw $9,0($8)
    addiu $20,$20,12
    addiu $21,$21,-1
#if GT3_INJECT_HOLD_AFTER > 0
    addiu $22,$0,14
    subu $22,$22,$21
    addiu $23,$0,GT3_INJECT_HOLD_AFTER
    beq $22,$23,guest_hold_for_recovery
    nop
#endif
    bne $21,$0,write_hook_loop
    nop
    sync
    /* Stock PCSX2's native EE cache syscall is 0x64. The JIT may optimize
     * it to a simulated delay; this is a guest-side request, not a proof of
     * coherent arbitrary hot patching. Recompiler behavior needs live test. */
guest_commit_write_finished:
    move $4,$0
    addiu $3,$0,0x64
    syscall
    nop
    jal 0x0028d6e8
    nop
    addiu $23,$0,1
    b guest_commit_return
    nop
/* Bounded research-only pause after N of 14 hook writes.
 * Guest stays in DIntr; the host may only set the data command to
 * rollback (1) or resume (2). Missing command times out to rollback.
 */
#if GT3_INJECT_HOLD_AFTER >= 0
guest_hold_for_recovery:
    load_mailbox $22
    addiu $23,$0,14
    subu $23,$23,$21
    sw $23,0xb30($22)
    sync
    lui $15,0x0040
hold_recovery_loop:
    lw $14,0xb34($22)
    addiu $13,$0,1
    beq $14,$13,guest_revert_hook_loop_start
    nop
    addiu $13,$0,2
    beq $14,$13,hold_resume
    nop
    addiu $15,$15,-1
    bnez $15,hold_recovery_loop
    nop
    b guest_revert_hook_loop_start
    nop
hold_resume:
    sw $0,0xb34($22)
    bne $21,$0,write_hook_loop
    nop
    b guest_commit_write_finished
    nop
#endif
/* Fail closed on any unexpected hook value: do not free potentially live
 * guest adapter code. Revert only exact audited proposed words, backwards.
 */
guest_revert_hook_loop_start:
    addiu $22,$0,14
    subu $22,$22,$21
    beq $22,$0,guest_revert_verified
    nop
    move $23,$20
guest_revert_validate:
    addiu $23,$23,-12
    lw $8,0($23)
    lw $9,8($23)
    lw $10,0($8)
    bne $10,$9,guest_unrecoverable_stop
    nop
    addiu $22,$22,-1
    bnez $22,guest_revert_validate
    nop
    addiu $22,$0,14
    subu $22,$22,$21
guest_revert_write:
    addiu $20,$20,-12
    lw $8,0($20)
    lw $9,4($20)
    sw $9,0($8)
    addiu $22,$22,-1
    bnez $22,guest_revert_write
    nop
guest_revert_verified:
    move $20,$16
    addiu $22,$0,14
guest_revert_check:
    lw $8,0($20)
    lw $9,4($20)
    lw $10,0($8)
    bne $10,$9,guest_unrecoverable_stop
    nop
    addiu $20,$20,12
    addiu $22,$22,-1
    bnez $22,guest_revert_check
    nop
    sync
    move $4,$0
    addiu $3,$0,0x64
    syscall
    nop
    jal 0x0028d6e8
    nop
    b guest_commit_abort
    nop
guest_unrecoverable_stop:
    load_mailbox $22
    addiu $23,$0,0x7f
    sw $23,0xb38($22)
    sync
1:  b 1b
    nop
guest_commit_release_abort:
    jal 0x0028d6e8
    nop
guest_commit_abort:
    move $23,$0
guest_commit_return:
    move $2,$23
    ld $16,16($29)
    ld $17,24($29)
    ld $18,32($29)
    ld $19,40($29)
    ld $20,48($29)
    ld $21,56($29)
    ld $22,64($29)
    ld $23,72($29)
    ld $31,96($29)
    jr $31
    addiu $29,$29,112
.balign 16
guest_commit_table:
