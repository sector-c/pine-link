/* GT3 USA 1.10 research-only original-SIF argument recorder.
 * Eleven distinct original driver call sites. Each landing copies the eight
 * MIPS register arguments to its own native-owned mailbox trace cell,
 * increments the call counter, and tail-JUMPS to the exact original SIF.
 * Trace cells: mailbox +0xC00 +0x40*site (8 register words $4..$11).
 * Does NOT replace PFIM/PFIS or intercept global SIF. Last-visit snapshot
 * only: do not assume a coherent thread or game-frame sample.
 * Load after native_adapter.S INSTEAD OF rpc_passthrough.inc.S.
 */

.globl gt3_sif_trace_00
gt3_sif_trace_00:
    load_mailbox $12
    sw $4,0xc00($12)
    sw $5,0xc04($12)
    sw $6,0xc08($12)
    sw $7,0xc0c($12)
    sw $8,0xc10($12)
    sw $9,0xc14($12)
    sw $10,0xc18($12)
    sw $11,0xc1c($12)
    sync
    lw $13,0xb90($12)
    addiu $13,$13,1
    sw $13,0xb90($12)
    j 0x00288b68
    nop

.globl gt3_sif_trace_01
gt3_sif_trace_01:
    load_mailbox $12
    sw $4,0xc40($12)
    sw $5,0xc44($12)
    sw $6,0xc48($12)
    sw $7,0xc4c($12)
    sw $8,0xc50($12)
    sw $9,0xc54($12)
    sw $10,0xc58($12)
    sw $11,0xc5c($12)
    sync
    lw $13,0xb94($12)
    addiu $13,$13,1
    sw $13,0xb94($12)
    j 0x00288b68
    nop

.globl gt3_sif_trace_02
gt3_sif_trace_02:
    load_mailbox $12
    sw $4,0xc80($12)
    sw $5,0xc84($12)
    sw $6,0xc88($12)
    sw $7,0xc8c($12)
    sw $8,0xc90($12)
    sw $9,0xc94($12)
    sw $10,0xc98($12)
    sw $11,0xc9c($12)
    sync
    lw $13,0xb98($12)
    addiu $13,$13,1
    sw $13,0xb98($12)
    j 0x00288b68
    nop

.globl gt3_sif_trace_03
gt3_sif_trace_03:
    load_mailbox $12
    sw $4,0xcc0($12)
    sw $5,0xcc4($12)
    sw $6,0xcc8($12)
    sw $7,0xccc($12)
    sw $8,0xcd0($12)
    sw $9,0xcd4($12)
    sw $10,0xcd8($12)
    sw $11,0xcdc($12)
    sync
    lw $13,0xb9c($12)
    addiu $13,$13,1
    sw $13,0xb9c($12)
    j 0x00288b68
    nop

.globl gt3_sif_trace_04
gt3_sif_trace_04:
    load_mailbox $12
    sw $4,0xd00($12)
    sw $5,0xd04($12)
    sw $6,0xd08($12)
    sw $7,0xd0c($12)
    sw $8,0xd10($12)
    sw $9,0xd14($12)
    sw $10,0xd18($12)
    sw $11,0xd1c($12)
    sync
    lw $13,0xba0($12)
    addiu $13,$13,1
    sw $13,0xba0($12)
    j 0x00288b68
    nop

.globl gt3_sif_trace_05
gt3_sif_trace_05:
    load_mailbox $12
    sw $4,0xd40($12)
    sw $5,0xd44($12)
    sw $6,0xd48($12)
    sw $7,0xd4c($12)
    sw $8,0xd50($12)
    sw $9,0xd54($12)
    sw $10,0xd58($12)
    sw $11,0xd5c($12)
    sync
    lw $13,0xba4($12)
    addiu $13,$13,1
    sw $13,0xba4($12)
    j 0x00288b68
    nop

.globl gt3_sif_trace_06
gt3_sif_trace_06:
    load_mailbox $12
    sw $4,0xd80($12)
    sw $5,0xd84($12)
    sw $6,0xd88($12)
    sw $7,0xd8c($12)
    sw $8,0xd90($12)
    sw $9,0xd94($12)
    sw $10,0xd98($12)
    sw $11,0xd9c($12)
    sync
    lw $13,0xba8($12)
    addiu $13,$13,1
    sw $13,0xba8($12)
    j 0x00288b68
    nop

.globl gt3_sif_trace_07
gt3_sif_trace_07:
    load_mailbox $12
    sw $4,0xdc0($12)
    sw $5,0xdc4($12)
    sw $6,0xdc8($12)
    sw $7,0xdcc($12)
    sw $8,0xdd0($12)
    sw $9,0xdd4($12)
    sw $10,0xdd8($12)
    sw $11,0xddc($12)
    sync
    lw $13,0xbac($12)
    addiu $13,$13,1
    sw $13,0xbac($12)
    j 0x00288d58
    nop

.globl gt3_sif_trace_08
gt3_sif_trace_08:
    load_mailbox $12
    sw $4,0xe00($12)
    sw $5,0xe04($12)
    sw $6,0xe08($12)
    sw $7,0xe0c($12)
    sw $8,0xe10($12)
    sw $9,0xe14($12)
    sw $10,0xe18($12)
    sw $11,0xe1c($12)
    sync
    lw $13,0xbb0($12)
    addiu $13,$13,1
    sw $13,0xbb0($12)
    j 0x00288d58
    nop

.globl gt3_sif_trace_09
gt3_sif_trace_09:
    load_mailbox $12
    sw $4,0xe40($12)
    sw $5,0xe44($12)
    sw $6,0xe48($12)
    sw $7,0xe4c($12)
    sw $8,0xe50($12)
    sw $9,0xe54($12)
    sw $10,0xe58($12)
    sw $11,0xe5c($12)
    sync
    lw $13,0xbb4($12)
    addiu $13,$13,1
    sw $13,0xbb4($12)
    j 0x00288d58
    nop

.globl gt3_sif_trace_10
gt3_sif_trace_10:
    load_mailbox $12
    sw $4,0xe80($12)
    sw $5,0xe84($12)
    sw $6,0xe88($12)
    sw $7,0xe8c($12)
    sw $8,0xe90($12)
    sw $9,0xe94($12)
    sw $10,0xe98($12)
    sw $11,0xe9c($12)
    sync
    lw $13,0xbb8($12)
    addiu $13,$13,1
    sw $13,0xbb8($12)
    j 0x00288d58
    nop
