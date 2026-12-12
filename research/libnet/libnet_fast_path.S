/* Shared non-blocking fast path for libnet_handoff.S (LN_NONBLOCKING),
 * installed by the host at 0x000C0080 inside the guest ring region
 * (0x000C0000-0x000CA3FF, the unused gap between the EE kernel and the game
 * ELF at 0x00100000). Game values come from the same table header as the
 * handoff (-include games/<game>.h); UNLOCK_OFF is `unlock - resume` of the
 * matching handoff build (research/libnet/build.py passes it).
 *
 * Region: +0 send head (guest), +4 send tail (host), +8 receive head (host),
 * +12 receive tail (guest), +0x80 this code, +0x1000 eight send slots,
 * +0x6000 eight receive slots. A slot is 0x880 bytes: word 0 the byte count
 * (a multiple of 64, at most 0x840), data from +64. Counters are
 * free-running 32-bit, slot = counter & 7.
 *   LN_CONTRACT_IMAGE_RECORDS: +0x40 the 64-byte "no data" receive reply.
 *     The lane is picked by mailbox; any reply that fits the caller's buffer
 *     is taken.
 *   LN_CONTRACT_CONTEXT_MAILBOX: +0x10 magic 'PLNB' (host, last),
 *     +0x14 receive epoch (host). The lane is picked by context and only the
 *     qualified envelope sizes are taken. Slot word 1 is the session epoch
 *     and word 2 the receive socket handle; a receive slot from an older
 *     epoch or for another socket is discarded.
 *
 * Called with the context lock held: $16 context, $17 op, $18 send bytes,
 * $19 reply bytes, $20 mailbox.
 * Not taken: return to the caller, which uses the blocking mailbox.
 * Taken: result 0 in $19, return UNLOCK_OFF bytes further (to `unlock`).
 * Uses only caller-saved registers. */
.set noreorder
.set noat
.set mips3
.text
#ifndef UNLOCK_OFF
#error UNLOCK_OFF required
#endif
#define HI(x) (((x) >> 16) & 0xffff)
#define LO(x) ((x) & 0xffff)
#ifdef LN_CONTRACT_IMAGE_RECORDS
#  define MB_TX (LN_ROUTINE + 528)   /* TX record of the blocking image */
#endif
.globl libnet_fast_path
libnet_fast_path:
    lui $8,0x000c
#ifdef LN_CONTRACT_IMAGE_RECORDS
    lui $9,HI(MB_TX)
    ori $9,$9,LO(MB_TX)
    bne $20,$9,receive
    addiu $10,$0,LN_OP_SEND
    bne $17,$10,decline
#else
    lui $9,HI(LN_CTX_TX)
    ori $9,$9,LO(LN_CTX_TX)
    bne $16,$9,receive
    addiu $10,$0,LN_OP_SEND
    bne $17,$10,decline
    addiu $10,$0,LN_FAST_SEND_BYTES
    bne $18,$10,decline
    addiu $10,$0,64
    bne $19,$10,decline
    nop
#endif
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
#ifdef LN_CONTRACT_CONTEXT_MAILBOX
    lw $10,0x14($8)             /* capture session before copying */
#endif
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
#ifdef LN_CONTRACT_CONTEXT_MAILBOX
    sw $10,4($13)
#endif
    sw $18,0($13)
    sync
    addiu $11,$11,1
    sw $11,0($8)                /* publish after the data */
    lw $14,72($16)              /* the request's byte count */
    sw $14,64($16)              /* reply: count sent, 0 */
    b taken
    sw $0,68($16)
receive:
#ifdef LN_CONTRACT_IMAGE_RECORDS
    addiu $10,$0,LN_OP_RECV
    bne $17,$10,decline
#else
    lui $11,HI(LN_CTX_RX)
    ori $11,$11,LO(LN_CTX_RX)
    bne $16,$11,decline
    addiu $10,$0,LN_OP_RECV
    bne $17,$10,decline
    addiu $10,$0,64
    bne $18,$10,decline
    addiu $10,$0,LN_FAST_REPLY_BYTES
    bne $19,$10,decline
    nop
receive_next:
#endif
    lw $11,8($8)
    lw $12,12($8)
    beq $11,$12,decline         /* nothing buffered: blocking mailbox */
    andi $13,$12,7
    sll $14,$13,11
    sll $13,$13,7
    addu $13,$13,$14
    addu $13,$13,$8
    addiu $13,$13,0x6000
#ifdef LN_CONTRACT_IMAGE_RECORDS
    lw $24,0($13)
    sltu $14,$19,$24
    bne $14,$0,decline          /* larger than the caller's reply buffer */
#else
    lw $14,4($13)               /* epoch tagged at host dequeue */
    lw $15,0x14($8)
    bne $14,$15,receive_stale
    lw $14,8($13)               /* destination socket handle */
    lw $15,64($16)              /* caller's socket handle */
    bne $14,$15,receive_stale
    lw $24,0($13)
    bne $24,$19,decline         /* not the qualified reply size */
#endif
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
#ifdef LN_CONTRACT_CONTEXT_MAILBOX
    b taken
    nop
receive_stale:
    sync
    addiu $12,$12,1
    sw $12,12($8)               /* discard only through guest-owned tail */
    b receive_next
    nop
#endif
taken:
    addiu $31,$31,UNLOCK_OFF
    jr $31
    move $19,$0
decline:
    jr $31
    nop
