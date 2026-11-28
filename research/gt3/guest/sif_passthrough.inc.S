/* GT3 USA 1.10 SIF driver diagnostic pass-through trampolines.
 * Append after real native_adapter.S, compile in a guest-owned arena.
 * The original GT3 call sites are not modified by this source.
 * Each stub increments exactly one counter at mailbox+0xb90+4*i and
 * tail-jumps to the original SIF function with caller RA/args unchanged.
 * Counters prove execution only at sites that are reached; unhit sites
 * must never be described as live-qualified.
 * Research ONLY. Do not install on non-disposable game sessions.
 */

.globl gt3_sif_passthrough_00
gt3_sif_passthrough_00:
    load_mailbox $12
    lw $13,0xb90($12)
    addiu $13,$13,1
    sw $13,0xb90($12)
    j 0x00288b68
    nop

.globl gt3_sif_passthrough_01
gt3_sif_passthrough_01:
    load_mailbox $12
    lw $13,0xb94($12)
    addiu $13,$13,1
    sw $13,0xb94($12)
    j 0x00288b68
    nop

.globl gt3_sif_passthrough_02
gt3_sif_passthrough_02:
    load_mailbox $12
    lw $13,0xb98($12)
    addiu $13,$13,1
    sw $13,0xb98($12)
    j 0x00288b68
    nop

.globl gt3_sif_passthrough_03
gt3_sif_passthrough_03:
    load_mailbox $12
    lw $13,0xb9c($12)
    addiu $13,$13,1
    sw $13,0xb9c($12)
    j 0x00288b68
    nop

.globl gt3_sif_passthrough_04
gt3_sif_passthrough_04:
    load_mailbox $12
    lw $13,0xba0($12)
    addiu $13,$13,1
    sw $13,0xba0($12)
    j 0x00288b68
    nop

.globl gt3_sif_passthrough_05
gt3_sif_passthrough_05:
    load_mailbox $12
    lw $13,0xba4($12)
    addiu $13,$13,1
    sw $13,0xba4($12)
    j 0x00288b68
    nop

.globl gt3_sif_passthrough_06
gt3_sif_passthrough_06:
    load_mailbox $12
    lw $13,0xba8($12)
    addiu $13,$13,1
    sw $13,0xba8($12)
    j 0x00288b68
    nop

.globl gt3_sif_passthrough_07
gt3_sif_passthrough_07:
    load_mailbox $12
    lw $13,0xbac($12)
    addiu $13,$13,1
    sw $13,0xbac($12)
    j 0x00288d58
    nop

.globl gt3_sif_passthrough_08
gt3_sif_passthrough_08:
    load_mailbox $12
    lw $13,0xbb0($12)
    addiu $13,$13,1
    sw $13,0xbb0($12)
    j 0x00288d58
    nop

.globl gt3_sif_passthrough_09
gt3_sif_passthrough_09:
    load_mailbox $12
    lw $13,0xbb4($12)
    addiu $13,$13,1
    sw $13,0xbb4($12)
    j 0x00288d58
    nop

.globl gt3_sif_passthrough_10
gt3_sif_passthrough_10:
    load_mailbox $12
    lw $13,0xbb8($12)
    addiu $13,$13,1
    sw $13,0xbb8($12)
    j 0x00288d58
    nop
