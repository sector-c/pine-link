/* TC4 non-blocking completion build: rpc_handoff_blocking.S plus a guarded
 * call into the host-installed fast path (rpc_fast_path.S), as for Cobra
 * (docs/games/cobra/cobra-nonblocking-completion.md). A send (op 14) and a
 * buffered receive (op 13) complete in the guest without waiting for the
 * host; everything else, a full send ring and an empty receive ring use the
 * blocking mailbox below unchanged. The original header follows.
 *
 Local cold-boot TC4 research shim, blocking-completion variant. No native
 * list or transport flag writes. Same lock and mailbox contract as
 * rpc_handoff.S, but instead of looping on the game's timed sleep until the
 * host acks, the thread blocks once on a per-context completion semaphore
 * (created on first use, kept). A timer alarm from the game's own timer
 * library checks the ack every 0.5 ms in interrupt context and signals once
 * when it matches. No guest-side timeout, like the original SIF completion.
 * Mailbox (ctx+0x7c0) words 0..24 unchanged; 28 semaphore id + 1, 32 handler
 * address, 36 semaphore id. */
.set noreorder
.set noat
.set mips3
.text
.globl handoff
/* 0.5 ms at the 147.456 MHz bus clock the game's TimerUSec2BusClock uses */
#define TICK_HI 0x1
#define TICK_LO 0x2000
handoff:
    bne $6,$0,invalid
    nop
    bne $11,$0,invalid
    nop
    bne $7,$9,invalid
    nop
    addiu $2,$4,0x40
    bne $2,$7,invalid
    nop
    lui $2,0xc2
    ori $3,$2,0x1080
    beq $4,$3,valid_context
    ori $3,$2,0x18c0
    beq $4,$3,valid_context
    ori $3,$2,0x2100
    bne $4,$3,invalid
    nop
valid_context:
    or $2,$8,$10
    andi $2,$2,0x3f
    bne $2,$0,invalid
    sltiu $2,$8,0x741
    beq $2,$0,invalid
    sltiu $2,$10,0x741
    beq $2,$0,invalid
    nop
    addiu $29,$29,-0x70
    sd $31,0x50($29)
    sd $16,0x40($29)
    sd $17,0x30($29)
    sd $18,0x20($29)
    sd $19,0x10($29)
    sd $20,0($29)
    move $16,$4
    move $17,$5
    move $18,$8
    move $19,$10
    /* The context's own native semaphore serializes this lane. */
    lw $4,0x28($16)
    .word 0x0c043568 /* WaitSema */
    nop
    bltz $2,exit
    nop
    addiu $20,$16,0x7c0 /* buffer+0x780; outside all qualified RPC envelopes */
    /* Non-blocking fast path (rpc_fast_path.S at 0xC0080), used only once the
     * host has installed it and written the magic word at 0xC0010 last. It
     * returns to `resume` when it does not take the request, or straight to
     * `unlock` with result 0 when it does. */
    lui $8,0x000c
    lw $9,0x10($8)
    lui $10,0x424e
    ori $10,$10,0x4c50 /* 'PLNB' */
    bne $9,$10,resume
    nop
    jal 0x000c0080
    nop
resume:
    lw $2,24($20)
    bne $2,$0,locked_error
    nop
    lw $2,0($20)
    lw $3,4($20)
    bne $2,$3,locked_error
    addiu $2,$2,1
    beq $2,$0,locked_error
    nop
    sw $17,8($20)
    sw $18,12($20)
    sw $19,16($20)
    sw $0,20($20)
    sync
    sw $2,0($20) /* request sequence is published last */
    move $17,$2
    lw $2,4($20)
    beq $2,$17,done
    lw $4,28($20) /* completion semaphore id + 1; 0 until created */
    bne $4,$0,arm
    addiu $4,$4,-1
    sw $0,0x58($29) /* ee_sema_t on the stack: count 0, max 1, init 0, 0, 0, 0 */
    addiu $2,$0,1
    sw $2,0x5c($29)
    sw $0,0x60($29)
    sw $0,0x64($29)
    sw $0,0x68($29)
    sw $0,0x6c($29)
    addiu $4,$29,0x58
    addiu $3,$0,0x40 /* CreateSema */
    syscall
    bltz $2,locked_error
    move $4,$2
    addiu $2,$2,1
    sw $2,28($20)
arm:
    bal here
    sw $4,36($20) /* semaphore id for the handler */
here:
    addiu $5,$31,%lo(handler-here)
    lui $4,TICK_HI
    ori $4,$4,TICK_LO
    .word 0x0c0464ac /* the game's SetTimerAlarm(bus clocks, handler, mailbox), as its timed sleep uses */
    move $6,$20
    bltz $2,locked_error
    lw $4,36($20)
    .word 0x0c043568 /* WaitSema: the one blocking wait */
    nop
    bltz $2,locked_error
    lw $3,4($20)
    bne $3,$17,locked_error
    nop
done:
    sync
    lw $19,20($20)
    b unlock
    nop
locked_error:
    addiu $19,$0,-1
    sw $19,24($20)
    sync
unlock:
    lw $4,0x28($16)
    .word 0x0c043560 /* SignalSema */
    nop
    move $2,$19
exit:
    ld $31,0x50($29)
    ld $16,0x40($29)
    ld $17,0x30($29)
    ld $18,0x20($29)
    ld $19,0x10($29)
    ld $20,0($29)
    jr $31
    addiu $29,$29,0x70
invalid:
    jr $31
    addiu $2,$0,-1
/* Timer alarm handler, called by the game's timer library in interrupt
 * context: a0 id, a1 scheduled, a2 actual, a3 mailbox. Returns the bus clocks
 * until the next call, or 0 to free the alarm (same contract as the handler
 * of the game's own timed sleep at 0x10e818). */
handler:
    lw $8,0($7)
    lw $9,4($7)
    beq $8,$9,wake
    lui $2,TICK_HI
    jr $31
    ori $2,$2,TICK_LO
wake:
    lw $4,36($7)
    addiu $3,$0,-0x43 /* iSignalSema, as the game's wrapper at 0x10d590 */
    syscall
    sync
    .word 0x42000038 /* ei, as the game's sleep handler does after iSignalSema */
    jr $31
    move $2,$0
