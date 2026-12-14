/* Shared handoff shim for games built on Sony's EE LIBNET (the libnet
 * multi-RPC routine that wraps sceSifMCallRpc to IOP service 0x80001201).
 * Users: Cobra The Arcade (EX and JP), Time Crisis 4, Tekken 5 DR (TED1, TEDL).
 *
 * The host writes this code over the game's own libnet RPC routine in RAM
 * (same entry, same arguments: a0 context, a1 op, a2 mode, a3 send buffer,
 * t0 send bytes, t1 receive buffer, t2 receive bytes, t3 end function,
 * 0(sp) end argument). Instead of calling the missing IOP service, the call
 * is published to a host mailbox and the game thread waits for the host's
 * ack. Every game-specific value comes from one table header
 * (research/libnet/games/<game>.h, passed with -include); nothing in this
 * file names a game. See research/libnet/README.md.
 *
 * Build (research/libnet/build.py does this):
 *   clang -target mipsel-linux-gnu -march=mips3 -mabi=32 -mno-abicalls
 *         -fno-pic -include games/<game>.h -DLN_COMPLETION=<n> -c this file
 *
 * Completion (LN_COMPLETION):
 *   LN_POLL (0)        loop on the game's timed sleep until the host acks
 *                      (at most 30000 polls of 1 ms)
 *   LN_BLOCKING (1)    block once on a per-lane completion semaphore; an
 *                      alarm from the game's own timer library checks the ack
 *                      every 0.5 ms in interrupt context and signals it once
 *   LN_NONBLOCKING (2) LN_BLOCKING plus a call into the host-installed fast
 *                      path (libnet_fast_path.S at 0x000C0080), which answers
 *                      sends and buffered receives in the guest at once
 *
 * Host contract (the table header defines exactly one):
 *   LN_CONTRACT_IMAGE_RECORDS (Cobra)
 *     Entry also checks the end argument, a non-zero reply, the context's
 *     service ID and buffer size and its semaphore. Two lanes (TX, RX), each
 *     with a host record inside this image: POLL at +488 (64-byte stride),
 *     BLOCKING/NONBLOCKING at +528 (36-byte stride, record words 28 semaphore
 *     id seeded -1, 32 handler address seeded by the host) and a shared
 *     ee_sema_t at +600 seeded {0, 1, 0, 0, 0, 0}. The fast path is called
 *     unconditionally (the host installs the rings before the shim). A fault
 *     parks the thread for good: the session must be disposed.
 *   LN_CONTEXT_MAILBOX (TC4, and the model for Tekken 5 DR)
 *     Entry accepts a list of up to three contexts. Each context's mailbox is
 *     at context+LN_MB_OFFSET. BLOCKING/NONBLOCKING keep semaphore id + 1 at
 *     mailbox+28 (0 until created on first use) and the id at +36, and the
 *     ee_sema_t is built on the stack. The fast path is called only once the
 *     host has written the magic 'PLNB' at 0x000C0010. A fault returns -1 to
 *     the caller and leaves the fault word set.
 *   LN_CONTRACT_MAILBOX_TABLE (Tekken 5 DR; poll and blocking builds)
 *     For games whose libnet allocates a context per thread on the heap, so
 *     neither the context address nor room beside it is known in advance.
 *     Entry checks as LN_CONTRACT_IMAGE_RECORDS, but any context bound to the
 *     service with a buffer of at most LN_MAX_ENVELOPE that holds the send
 *     and the reply is accepted (Tekken binds its static interface contexts
 *     with 0x800 bytes, its per-thread ones with 0x840), and the send and
 *     reply buffer is the caller's (a3 = t1), not context+0x40. Mailboxes are
 *     LN_TABLE_SLOTS slots of 64 bytes at LN_TABLE (host-zeroed, in the
 *     kernel/ELF gap): mailbox words as below, then +40 the context the call
 *     came from (0 = free) and +44 the request's buffer address. Each call
 *     claims a free slot with interrupts off and releases it (+40 = 0) when
 *     it returns, so slots count calls in flight, not contexts. When every
 *     slot is busy the call sleeps 1 ms and tries again. A slot keeps its
 *     semaphore and sequence across calls. Semaphore words, fault behaviour
 *     and the alarm as LN_CONTRACT_CONTEXT_MAILBOX; a faulted slot stays
 *     claimed with its fault word set.
 *
 * Mailbox words (both contracts): 0 seq (guest), 4 ack (host), 8 op,
 * 12 send bytes, 16 reply bytes, 20 result (host), 24 fault.
 *
 * Labels used by the host and the tests: resume, unlock, handler.
 */
.set noreorder
.set noat
.set mips3
.text

#define LN_POLL 0
#define LN_BLOCKING 1
#define LN_NONBLOCKING 2
#ifndef LN_COMPLETION
#error LN_COMPLETION required (0 poll, 1 blocking, 2 nonblocking)
#endif
#if defined(LN_CONTRACT_IMAGE_RECORDS) + defined(LN_CONTRACT_CONTEXT_MAILBOX) + \
    defined(LN_CONTRACT_MAILBOX_TABLE) != 1
#error the game table must define exactly one LN_CONTRACT_*
#endif
#if defined(LN_CONTRACT_MAILBOX_TABLE) && LN_COMPLETION == LN_NONBLOCKING
#error LN_CONTRACT_MAILBOX_TABLE has no fast path yet (poll and blocking only)
#endif

/* 0.5 ms at the 147.456 MHz bus clock used by TimerUSec2BusClock */
#define TICK_HI 0x1
#define TICK_LO 0x2000
#define HI(x) (((x) >> 16) & 0xffff)
#define LO(x) ((x) & 0xffff)

#ifdef LN_CONTRACT_IMAGE_RECORDS
#  if LN_COMPLETION == LN_POLL
#    define RECORD 488
#    define STRIDE 64
#  else
#    define RECORD 528
#    define STRIDE 36
#  endif
#  define MB (LN_ROUTINE + RECORD)
#  define FRAME 0x60
#  define SEMA_WORD 28
#  define FAULT retain_fault
#else  /* context mailbox, mailbox table */
#  if LN_COMPLETION == LN_POLL
#    define FRAME 0x60
#  else
#    define FRAME 0x70
#  endif
#  define SEMA_WORD 36
#  define FAULT locked_error
#endif

.globl libnet_handoff
libnet_handoff:
/* ---- entry checks: anything unexpected returns -1 untouched ---- */
#ifdef LN_CONTRACT_IMAGE_RECORDS
    bne $6,$0,invalid
    nop
    bne $11,$0,invalid
    lw $2,0($29)
    bne $2,$0,invalid
    nop
    addiu $2,$4,64
    bne $2,$7,invalid
    nop
    bne $7,$9,invalid
    or $2,$8,$10
    andi $2,$2,63
    bne $2,$0,invalid
    sltiu $2,$8,LN_MAX_ENVELOPE+1
    beq $2,$0,invalid
    sltiu $2,$10,LN_MAX_ENVELOPE+1
    beq $2,$0,invalid
    nop
    beq $10,$0,invalid
    lui $2,HI(LN_CTX_TX)
    ori $3,$2,LO(LN_CTX_TX)
    beq $4,$3,tx
    ori $3,$2,LO(LN_CTX_RX)
    bne $4,$3,invalid
    addiu $3,$0,STRIDE
    b selected
    nop
tx:
    move $3,$0
selected:
    lui $2,HI(MB)
    ori $2,$2,LO(MB)
    addu $3,$3,$2           /* $3 lane record */
    lw $2,0x10($4)
    lui $1,0x8000
    ori $1,$1,0x1201        /* the libnet IOP service ID */
    bne $2,$1,invalid
    lw $2,0x30($4)
    addiu $1,$0,LN_MAX_ENVELOPE
    bne $2,$1,invalid
    lw $2,0x28($4)          /* the context's own semaphore */
    bltz $2,invalid
    nop
#elif defined(LN_CONTRACT_MAILBOX_TABLE)
    /* loads in delay slots only clobber $1-$3 on the way to `invalid` */
    bne $6,$0,invalid
    lw $2,0($29)
    bne $11,$0,invalid
    or $3,$8,$10
    bne $2,$0,invalid
    or $3,$3,$7
    bne $7,$9,invalid
    andi $3,$3,63           /* sizes and buffer 64-byte aligned */
    bne $3,$0,invalid
    sltiu $2,$8,LN_MAX_ENVELOPE+1
    beq $2,$0,invalid
    sltiu $2,$10,LN_MAX_ENVELOPE+1
    beq $2,$0,invalid
    lw $2,0x10($4)
    beq $10,$0,invalid
    lui $1,0x8000
    ori $1,$1,0x1201        /* the libnet IOP service ID */
    bne $2,$1,invalid
    lw $2,0x30($4)          /* the context's bound buffer size: the static */
    sltiu $1,$2,LN_MAX_ENVELOPE+1  /* interface contexts bind 0x800, the per- */
    beq $1,$0,invalid       /* thread heap contexts 0x840 */
    sltu $1,$2,$8
    bne $1,$0,invalid       /* send larger than the buffer */
    sltu $1,$2,$10
    bne $1,$0,invalid       /* reply larger than the buffer */
    lw $2,0x28($4)          /* the context's own semaphore */
    bltz $2,invalid
    nop
#else
    bne $6,$0,invalid
    nop
    bne $11,$0,invalid
    nop
    bne $7,$9,invalid
    nop
    addiu $2,$4,0x40
    bne $2,$7,invalid
    nop
    lui $2,HI(LN_CTX_0)
#  ifdef LN_CTX_1
    ori $3,$2,LO(LN_CTX_0)
    beq $4,$3,valid_context
#    ifdef LN_CTX_2
    ori $3,$2,LO(LN_CTX_1)
    beq $4,$3,valid_context
    ori $3,$2,LO(LN_CTX_2)
#    else
    ori $3,$2,LO(LN_CTX_1)
#    endif
#  else
    ori $3,$2,LO(LN_CTX_0)
#  endif
    bne $4,$3,invalid
    nop
valid_context:
    or $2,$8,$10
    andi $2,$2,0x3f
    bne $2,$0,invalid
    sltiu $2,$8,LN_MAX_ENVELOPE+1
    beq $2,$0,invalid
    sltiu $2,$10,LN_MAX_ENVELOPE+1
    beq $2,$0,invalid
    nop
#endif

/* ---- take the context lock ---- */
    addiu $29,$29,-FRAME
    sd $31,0x50($29)
    sd $16,0x40($29)
    sd $17,0x30($29)
    sd $18,0x20($29)
    sd $19,0x10($29)
    sd $20,0($29)
    move $16,$4             /* s0 context */
    move $17,$5             /* s1 op */
    move $18,$8             /* s2 send bytes */
    move $19,$10            /* s3 reply bytes */
#ifdef LN_CONTRACT_IMAGE_RECORDS
    move $20,$3             /* s4 mailbox (lane record) */
    jal LN_WAIT_SEMA
    move $4,$2
    bltz $2,exit
    nop
#elif defined(LN_CONTRACT_MAILBOX_TABLE)
    sw $7,0x48($29)         /* the caller's buffer */
    /* The context's own native semaphore serializes this context. */
    lw $4,0x28($16)
    jal LN_WAIT_SEMA
    nop
    bltz $2,exit
    nop
    /* s4 = a free slot for this request, claimed with interrupts off
     * (another thread may be claiming one for its own context). The slot is
     * released when the call returns, so slots count calls in flight. */
claim_retry:
    lui $20,HI(LN_TABLE)
    ori $20,$20,LO(LN_TABLE)
    addiu $9,$20,LN_TABLE_SLOTS*64
di_retry:
    .word 0x42000039        /* di */
    .word 0x0000040f        /* sync.p */
    mfc0 $8,$12
    lui $10,0x1             /* Status.EIE still set: di did not take, retry */
    and $8,$8,$10
    bne $8,$0,di_retry
    nop
claim:
    lw $8,40($20)
    beq $8,$0,claimed
    lw $8,0x48($29)         /* $8 = the caller's buffer */
    addiu $20,$20,64
    bne $20,$9,claim
    nop
    .word 0x42000038        /* ei */
    jal LN_SLEEP            /* every slot busy: wait 1 ms and try again */
    addiu $4,$0,1000
    b claim_retry
    nop
claimed:
    sw $16,40($20)
    sync
    .word 0x42000038        /* ei */
    sw $8,44($20)           /* where the host finds the request and puts the reply */
#else
    /* The context's own native semaphore serializes this lane. */
    lw $4,0x28($16)
    jal LN_WAIT_SEMA
    nop
    bltz $2,exit
    nop
    addiu $20,$16,LN_MB_OFFSET  /* s4 mailbox, outside all qualified envelopes */
#endif

/* ---- non-blocking fast path: returns to resume when it does not take the
 * request, or straight to unlock with result 0 when it does ---- */
#if LN_COMPLETION == LN_NONBLOCKING
#  ifdef LN_CONTRACT_CONTEXT_MAILBOX
    lui $8,0x000c
    lw $9,0x10($8)
    lui $10,0x424e
    ori $10,$10,0x4c50      /* 'PLNB': the host installed the fast path */
    bne $9,$10,resume
    nop
#  endif
    jal 0x000c0080
    nop
resume:
#endif

/* ---- publish the request (sequence last) ---- */
#if defined(LN_CONTRACT_IMAGE_RECORDS) && LN_COMPLETION != LN_POLL
    lw $2,24($20)
    bne $2,$0,FAULT
    lw $2,0($20)
    lw $3,4($20)
    bne $2,$3,FAULT
    addiu $2,$2,1
    beq $2,$0,FAULT
    sw $17,8($20)
    sw $18,12($20)
    sw $19,16($20)
#else
    lw $2,24($20)
    bne $2,$0,FAULT
#  ifdef LN_CONTRACT_IMAGE_RECORDS
    lw $2,0($20)
#  else
    nop
    lw $2,0($20)
#  endif
    lw $3,4($20)
    bne $2,$3,FAULT
    addiu $2,$2,1
    beq $2,$0,FAULT
    nop
    sw $17,8($20)
    sw $18,12($20)
    sw $19,16($20)
    sw $0,20($20)
#endif
    sync
    sw $2,0($20)
    move $17,$2             /* s1 now the published sequence */

/* ---- wait for the ack ---- */
#if LN_COMPLETION == LN_POLL
    addiu $18,$0,30000
poll:
    lw $2,4($20)
    beq $2,$17,done
    nop
    addiu $18,$18,-1
    beq $18,$0,FAULT
    nop
    jal LN_SLEEP
    addiu $4,$0,1000
#  ifdef LN_CONTRACT_IMAGE_RECORDS
    bltz $2,FAULT
    nop
#  endif
    b poll
    nop
done:
    sync
    lw $19,20($20)
    b unlock
#ifdef LN_CONTRACT_MAILBOX_TABLE
    sw $0,40($20)           /* release the slot */
#else
    nop
#endif
#elif defined(LN_CONTRACT_IMAGE_RECORDS)
    lw $4,28($20)           /* semaphore id, -1 until created */
    bgez $4,arm
    addiu $3,$0,0x40        /* CreateSema */
    lui $4,HI(MB)
    ori $4,$4,LO(MB)+72     /* the seeded ee_sema_t at image+600 */
    syscall
    bltz $2,FAULT
    sw $2,28($20)
arm:
    lw $2,4($20)
    beq $2,$17,done
    lw $5,32($20)           /* handler address, seeded by the host */
    lui $4,TICK_HI
    ori $4,$4,TICK_LO
    jal LN_SET_ALARM        /* the game's SetTimerAlarm(clocks, handler, record) */
    move $6,$20
    bltz $2,FAULT
    lw $4,28($20)
    jal LN_WAIT_SEMA        /* the one blocking wait */
    nop
    bltz $2,FAULT
    lw $3,4($20)
    bne $3,$17,FAULT
done:
    sync
    b unlock
    lw $19,20($20)
#else
    lw $2,4($20)
    beq $2,$17,done
    lw $4,28($20)           /* semaphore id + 1; 0 until created */
    bne $4,$0,arm
    addiu $4,$4,-1
    sw $0,0x58($29)         /* ee_sema_t on the stack: count 0, max 1, init 0, 0, 0, 0 */
    addiu $2,$0,1
    sw $2,0x5c($29)
    sw $0,0x60($29)
    sw $0,0x64($29)
    sw $0,0x68($29)
    sw $0,0x6c($29)
    addiu $4,$29,0x58
    addiu $3,$0,0x40        /* CreateSema */
    syscall
    bltz $2,FAULT
    move $4,$2
    addiu $2,$2,1
    sw $2,28($20)
arm:
    bal here
    sw $4,36($20)           /* semaphore id for the handler */
here:
    addiu $5,$31,%lo(handler-here)
    lui $4,TICK_HI
    ori $4,$4,TICK_LO
    jal LN_SET_ALARM        /* the game's SetTimerAlarm(clocks, handler, mailbox) */
    move $6,$20
    bltz $2,FAULT
    lw $4,36($20)
    jal LN_WAIT_SEMA        /* the one blocking wait */
    nop
    bltz $2,FAULT
    lw $3,4($20)
    bne $3,$17,FAULT
    nop
done:
    sync
    lw $19,20($20)
    b unlock
#ifdef LN_CONTRACT_MAILBOX_TABLE
    sw $0,40($20)           /* release the slot */
#else
    nop
#endif
#endif

/* ---- fault, unlock, return ---- */
#ifdef LN_CONTRACT_IMAGE_RECORDS
retain_fault:               /* park the thread: whole-session disposal */
    addiu $2,$0,-1
    sw $2,24($20)
#  if LN_COMPLETION == LN_POLL
    sync
retained:
    jal LN_SLEEP
    addiu $4,$0,1000
    b retained
    nop
unlock:
    lw $4,0x28($16)
    jal LN_SIGNAL_SEMA
    nop
    bltz $2,signal_error
    nop
    b exit
    move $2,$19
signal_error:
    b retain_fault
    nop
#  else
retained:
    jal LN_SLEEP
    addiu $4,$0,1000
    b retained
unlock:
    lw $4,0x28($16)
    jal LN_SIGNAL_SEMA
    nop
    bltz $2,retain_fault
    move $2,$19
#  endif
#else
locked_error:               /* return -1, fault word set */
    addiu $19,$0,-1
    sw $19,24($20)
    sync
unlock:
    lw $4,0x28($16)
    jal LN_SIGNAL_SEMA
    nop
    move $2,$19
#endif
exit:
    ld $31,0x50($29)
    ld $16,0x40($29)
    ld $17,0x30($29)
    ld $18,0x20($29)
    ld $19,0x10($29)
    ld $20,0($29)
    jr $31
    addiu $29,$29,FRAME
invalid:
    jr $31
    addiu $2,$0,-1

#if LN_COMPLETION != LN_POLL
/* Timer alarm handler, called by the game's timer library in interrupt
 * context: a0 id, a1 scheduled, a2 actual, a3 mailbox. Returns the bus clocks
 * until the next call, or 0 to free the alarm: the same contract as the
 * handler of the game's own timed sleep. */
handler:
    lw $8,0($7)
    lw $9,4($7)
    beq $8,$9,wake
    lui $2,TICK_HI
    jr $31
    ori $2,$2,TICK_LO
wake:
    lw $4,SEMA_WORD($7)
    addiu $3,$0,-0x43       /* iSignalSema */
    syscall
    sync
    .word 0x42000038        /* ei, as the game's own sleep handler does */
    jr $31
    move $2,$0
#endif
