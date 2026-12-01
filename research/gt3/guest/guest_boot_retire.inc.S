/* RESEARCH ONLY. Called by stage0 via tail jump after successful guest
 * commit. All instructions below execute from the independently
 * guest-memalign-owned resident, never from the boot block being freed.
 * Stage0's saved 0x180-byte frame stays live at $sp on entry.
 * RTOK is a guest-free-return marker, not global reset/JIT exclusivity.
 */
.set noreorder
.set noat
.text
.balign 16
.globl guest_bootstrap_retire
guest_bootstrap_retire:
    load_mailbox $12
    lui $13,0x5254
    ori $13,$13,0x494e
    sw $13,0xb40($12)       /* RTIN */
    lui $8,0x004a
    ori $8,$8,0x9ecc
    lw $9,0($8)
    sw $9,0xb44($12)        /* before free-list head */
    lui $4,0x004a
    ori $4,$4,0x9ec0
    lui $5,GT3_BOOT_BASE_HI
    ori $5,$5,GT3_BOOT_BASE_LO
    jal 0x0026ad88         /* original GT3 free(context,boot_base) */
    nop
    load_mailbox $12
    lui $8,0x004a
    ori $8,$8,0x9ecc
    lw $9,0($8)
    sw $9,0xb48($12)        /* free-list head after */
    lw $10,0($9)
    sw $10,0xb50($12)
    lw $10,4($9)
    sw $10,0xb54($12)
    lw $10,8($9)
    sw $10,0xb58($12)
    lw $10,12($9)
    sw $10,0xb5c($12)
    lui $13,0x5254
    ori $13,$13,0x4f4b
    sync
    sw $13,0xb40($12)       /* RTOK */
    sync
    /* Restore exactly the bootstrap prologue's register and HI/LO saves.
     * Do not return into the released boot arena after native free.
     */
    ld $8,0x140($29)
    ld $9,0x148($29)
    mthi $8
    mtlo $9
    ld $1,32($29)
    ld $2,40($29)
    ld $3,48($29)
    ld $4,56($29)
    ld $5,64($29)
    ld $6,72($29)
    ld $7,80($29)
    ld $8,88($29)
    ld $9,96($29)
    ld $10,104($29)
    ld $11,112($29)
    ld $12,120($29)
    ld $13,128($29)
    ld $14,136($29)
    ld $15,144($29)
    ld $16,152($29)
    ld $17,160($29)
    ld $18,168($29)
    ld $19,176($29)
    ld $20,184($29)
    ld $21,192($29)
    ld $22,200($29)
    ld $23,208($29)
    ld $24,216($29)
    ld $25,224($29)
    ld $28,248($29)
    ld $30,264($29)
    ld $31,272($29)
    addiu $29,$29,0x180
    j 0x0026c3b4
    nop
