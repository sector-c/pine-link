/* Stock PCSX2 GT3 ELF override boot handshake proof, disposable only.
 * Entry runs before original 0x01000008; dedicated PT_LOAD region is owned
 * by override ELF, not original GT3 receive_frames. Registers v0/v1/t0/at
 * are initialized by original entrypoint before first use.
 */
.set noreorder
.set noat
.text
.globl _start
_start:
    lui $2,0x0105
    ori $2,$2,0x2000
    lui $3,0x504c
    ori $3,$3,0x4e4b
    sw $3,0($2)
    addiu $3,$0,1
    sw $3,4($2)
    lui $8,0x0800
    ori $8,$8,0x0000
poll_host:
    lw $3,8($2)
    lui $1,0x4143
    ori $1,$1,0x4b21
    beq $3,$1,release
    nop
    addiu $8,$8,-1
    bne $8,$0,poll_host
    nop
    addiu $3,$0,3
    sw $3,12($2)
    b resume
    nop
release:
    addiu $3,$0,2
    sw $3,12($2)
resume:
    j 0x01000008
    nop
.balign 16
.org 0x200
boot_state:
    .word 0,0,0,0
