/* One native-owned relay landing per audited GT3 US 1.10 SIF call site.
 * Pass-through audit only: increment per-site counter then tail-JUMP to the
 * EXACT original SIF entry; all existing call arguments and RA are intact.
 * DO NOT switch to actual relay until original i.LINK lifecycle is qualified.
 * Load this whole file after native_adapter.S. Counters @ mailbox +0xb90.
 * Uses caller-scratch t4/t5 only, preserves all required call arguments.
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
