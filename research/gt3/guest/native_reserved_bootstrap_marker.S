/* Disposable research ONLY: guest marker from a structurally reserved native
 * arena, not from GT3's active i.LINK receive_frames buffer.
 * Original GT3 US 1.10: 0x0026C3AC = sd $s0,0($sp), delay slot 0x0026C3B0
 * = sd $ra,0x10($sp). Execute skipped sd and return to 0x0026C3B4.
 * Restore initial executable word before returning to original malloc.
 * NOT an automatic installer, no active-native-free, no user VM use.
 */
.set noreorder
.set noat
.text
.globl stage0
stage0:
    sd $16, 0($29)
    addiu $29,$29,-48
    sd $8,0($29)
    sd $9,8($29)
    sd $3,16($29)
    sd $31,24($29)
    lui $8,STATE_HI
    ori $8,$8,STATE_LO
    lui $9,0x5155
    ori $9,$9,0x4254
    sw $9,0($8)
    sync
    lui $8,0x0026
    ori $8,$8,0xc3ac
    lui $9,0xffb0
    sw $9,0($8)
    sync
    addiu $3,$0,0x64
    syscall
    nop
    ld $8,0($29)
    ld $9,8($29)
    ld $3,16($29)
    ld $31,24($29)
    addiu $29,$29,48
    j 0x0026c3b4
    nop
    .org 0x200
.globl stage0_state
stage0_state:
    .word 0
    .org 0x400
