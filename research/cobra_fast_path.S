/* Non-blocking fast path for cobra_handoff_nonblocking.S, installed by the host
 * at 0x000C0080 inside the guest ring region (0x000C0000-0x000CA3FF, the
 * unused gap between the EE kernel and the game ELF at 0x00100000).
 *
 * Region: +0 send head (guest), +4 send tail (host), +8 receive head (host),
 * +12 receive tail (guest), +0x40 the 64-byte "no data" receive reply,
 * +0x80 this code, +0x1000 eight send slots, +0x6000 eight receive slots.
 * A slot is 0x880 bytes: word 0 the byte count (a multiple of 64, at most
 * 0x840), data from +64. Counters are free-running 32-bit, slot = counter & 7.
 *
 * Called with the context lock held: $16 context, $17 op, $18 send bytes,
 * $19 reply bytes, $20 lane record (the send record is the mailbox base).
 * Not taken: return to the caller, which uses the blocking mailbox.
 * Taken: result 0 in $19, return UNLOCK_OFF bytes further (to `unlock`).
 * Uses only caller-saved registers. */
.set noreorder
.set noat
.set mips3
.text
.globl cobra_fast_path
#ifdef CBR_JP
#define MB_LO 0x9e28
#else
#define MB_LO 0x9ca8
#endif
#ifndef UNLOCK_OFF
#error UNLOCK_OFF required
#endif
cobra_fast_path:
    lui $8,0x000c
    lui $9,0x25
    ori $9,$9,MB_LO
    bne $20,$9,receive
    addiu $10,$0,14
    bne $17,$10,decline
    lw $11,0($8)
    lw $12,4($8)
    subu $13,$11,$12
    sltiu $13,$13,8
    beq $13,$0,decline          /* send ring full: blocking mailbox */
    andi $13,$11,7
    sll $14,$13,11
    sll $13,$13,7
    addu $13,$13,$14            /* slot index * 0x880 */
    addu $13,$13,$8
    addiu $13,$13,0x1000
    addiu $14,$16,64
    addiu $15,$13,64
    move $24,$18
send_copy:
    beq $24,$0,send_done
    lw $25,0($14)
    sw $25,0($15)
    addiu $14,$14,4
    addiu $15,$15,4
    b send_copy
    addiu $24,$24,-4
send_done:
    sw $18,0($13)
    sync
    addiu $11,$11,1
    sw $11,0($8)                /* publish after the data */
    lw $14,72($16)              /* the request's byte count */
    sw $14,64($16)              /* reply: count sent, 0 */
    b taken
    sw $0,68($16)
receive:
    addiu $10,$0,13
    bne $17,$10,decline
    lw $11,8($8)
    lw $12,12($8)
    beq $11,$12,decline         /* nothing buffered: blocking mailbox */
    andi $13,$12,7
    sll $14,$13,11
    sll $13,$13,7
    addu $13,$13,$14
    addu $13,$13,$8
    addiu $13,$13,0x6000
    lw $24,0($13)
    sltu $14,$19,$24
    bne $14,$0,decline          /* larger than the caller's reply buffer */
    addiu $14,$13,64
    addiu $15,$16,64
receive_copy:
    beq $24,$0,receive_done
    lw $25,0($14)
    sw $25,0($15)
    addiu $14,$14,4
    addiu $15,$15,4
    b receive_copy
    addiu $24,$24,-4
receive_done:
    sync
    addiu $12,$12,1
    sw $12,12($8)               /* release the slot after the copy */
taken:
    addiu $31,$31,UNLOCK_OFF
    jr $31
    move $19,$0
decline:
    jr $31
    nop
