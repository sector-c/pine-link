/* Reconstructed 22-word original-boot handoff; research / disposable only.
 * Executes after original ImageLoader, before ExecPS2.
 * Preserve original delay slot and wrapper ABI.
 * Copy pre-populated, checksum-verified gate into post-CORE zero cave.
 * Never assume payload bytes survive the boot-time global heap clear.
 */
.set noreorder
.set noat
.text
.globl boot_candidate
boot_candidate:
    lui $8,0x0035
    lui $9,0x004b
    ori $9,$9,0xac3c
    sw $9,0x31d0($8)
    lui $8,0x0101
    ori $8,$8,0xb78c
    lui $9,0x0028
    ori $9,$9,0xe760
    addiu $10,$0,8
copy_gate:
    lw $11,0($8)
    sw $11,0($9)
    addiu $8,$8,4
    addiu $10,$10,-1
    bne $10,$0,copy_gate
    addiu $9,$9,4
    lui $8,0x0011
    lui $9,0x0c0a
    ori $9,$9,0x39d8
    sw $9,0x52cc($8)
    sync
    j 0x01016f70
    nop
