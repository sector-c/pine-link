/* GT3 1.10 research-only relocated bootstrap; not a production installer.
 * This file is the native_alloc_pineonly.S experiment with its command/status
 * mailbox moved from unowned 0x0049F000 to BOOT_BASE+0x2C0. The host must
 * FIRST reserve and stage an exclusively validated native heap arena while
 * the EE CPU thread is positively stopped; no borrowed receive-frame buffer.
 * The host must independently establish every lifecycle/execution boundary.
 * The bootstrap's original native heap reservation is NOT freed here.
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
    lui $12, STATE_HI
    ori $12,$12,STATE_LO
    lw $13, 0($12)
    bne $13,$0,finished
    nop
    addiu $13,$0,1
    sw $13,0($12)
    addiu $4,$0,64
    lui $5,0x0000
    ori $5,$5,0x8000
    jal 0x0026c428
    nop
    lui $12, STATE_HI
    ori $12,$12,STATE_LO
    sw $2,4($12)
    beq $2,$0,allocation_fail
    nop
    andi $13,$2,63
    bne $13,$0,allocation_fail
    nop
    addiu $13,$0,2
    sw $13,0($12)
    b wait_for_pine
    nop
allocation_fail:
    addiu $13,$0,5
    sw $13,0($12)
    b finished
    nop
/* The actual GT3 malloc caller is blocked in its own EE thread while
 * host sends only code/data into the newly allocated native Rep. PINE never
 * changes an original hook. Timeout/invalid command frees the block and
 * resumes original game with no adapter hooks activated. */
wait_for_pine:
    lui $15,0x7fff
    ori $15,$15,0xffff
wait_for_host_command:
    lui $12, STATE_HI
    ori $12,$12,STATE_LO
    lw $13,8($12)
    addiu $14,$0,7
    beq $13,$14,execute_guest_commit
    nop
    bne $13,$0,precommit_abort
    nop
    addiu $15,$15,-1
    bne $15,$0,wait_for_host_command
    nop
precommit_abort:
    addiu $13,$0,5
    sw $13,0($12)
    lw $5,4($12)
    beq $5,$0,finished
    nop
    /* Capture free-list head and native address chain immediately before free. */
    lui $8,0x004a
    ori $8,$8,0x9ecc
    lw $9,0($8)
    sw $9,28($12)
    lui $4,0x004a
    ori $4,$4,0x9ec0
    jal 0x0026ad88
    nop
    /* Capture native allocator flags BEFORE the game malloc caller resumes. */
    lui $12, STATE_HI
    ori $12,$12,STATE_LO
    lw $8,4($12)
    lw $9,-8($8)
    sw $9,20($12)
    lw $9,-4($8)
    sw $9,24($12)
    lui $8,0x004a
    ori $8,$8,0x9ecc
    lw $9,0($8)
    sw $9,32($12)
    lw $10,0($9)
    sw $10,36($12)
    lw $10,4($9)
    sw $10,40($12)
    lw $10,8($9)
    sw $10,44($12)
    lw $10,12($9)
    sw $10,48($12)
    b finished
    nop
execute_guest_commit:
    addiu $13,$0,9
    sw $13,0($12)
    lw $25,4($12)
    addiu $25,$25,0xab0
    jalr $25
    nop
    lui $12, STATE_HI
    ori $12,$12,STATE_LO
    beq $2,$0,precommit_abort
    nop
    addiu $13,$0,11
    sw $13,0($12)
    b finished
    nop
finished:
    /* Last live research alternative: original game's CPU context restores
     * its own one-word malloc entry after successful commit OR safe abort.
     * This is NOT a reliable hot-attach lease on user-owned PCSX2. */
    lui $8,0x0026
    ori $8,$8,0xc3ac
    lui $9,0xffb0
    sw $9,0($8)
    sync
    addiu $3,$0,0x64
    syscall
    nop
    lui $12, STATE_HI
    ori $12,$12,STATE_LO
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
