/* Non-blocking completion build: cobra_handoff_blocking.S plus one hook.
 *
 * Why: PCSX2 runs each frame's emulation as fast as it can and then sleeps
 * in the frame limiter until vsync is due. A game thread that waits for the
 * PINE host leaves the EE idle, so emulated time races to the end of the
 * frame and the host's reply (1-2 ms of wall time) lands at the next vblank.
 * Every host round trip in a frame cost a whole vblank: 30 FPS instead of 60.
 *
 * After taking the context lock the routine calls the fast path that the
 * host installs at 0xC0080 (cobra_fast_path.S). A send (op 14) is copied into
 * a guest send ring and answered at once; a receive (op 13) is answered at
 * once from a guest receive ring the host fills ahead of time. The fast path
 * returns to `resume` when it does not take the request (any other op, a full
 * send ring, an empty receive ring), and the request then uses the blocking
 * mailbox below exactly as in cobra_handoff_blocking.S. When it takes the
 * request it returns to `unlock` with result 0 (UNLOCK_OFF bytes past
 * `resume`, checked by the build test).
 *
 * Image (624 bytes, the original routine footprint): code, then at +528 the
 * TX record, +564 the RX record (36 bytes each), +600 a shared ee_sema_t.
 * Record words: 0 seq, 4 ack, 8 op, 12 send, 16 reply, 20 result, 24 fault
 * (host contract unchanged), 28 semaphore id (host seeds -1), 32 handler
 * address (host seeds). ee_sema_t is seeded {0, 1, 0, 0, 0, 0}. */
.set noreorder
.set noat
.set mips3
.text
.globl cobra_handoff_nonblocking
/* 0.5 ms at the 147.456 MHz bus clock used by TimerUSec2BusClock */
#define TICK_HI 0x1
#define TICK_LO 0x2000
#ifdef CBR_JP
#define TX_CTX 0x3280
#define RX_CTX 0x3b00
#define MB_LO 0x9e28
#define WAIT 0x0c05dc78
#define SIGNAL 0x0c05dc70
#define SLEEP 0x0c05e086
#define ALARM 0x0c060bbc
#else
#define TX_CTX 0x3080
#define RX_CTX 0x3900
#define MB_LO 0x9ca8
#define WAIT 0x0c05dc28
#define SIGNAL 0x0c05dc20
#define SLEEP 0x0c05e036
#define ALARM 0x0c060b6c
#endif
cobra_handoff_nonblocking:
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
    sltiu $2,$8,0x841
    beq $2,$0,invalid
    sltiu $2,$10,0x841
    beq $2,$0,invalid
    nop
    beq $10,$0,invalid
    lui $2,0xc7
    ori $3,$2,TX_CTX
    beq $4,$3,tx
    ori $3,$2,RX_CTX
    bne $4,$3,invalid
    addiu $3,$0,36
    b selected
    nop
tx:
    move $3,$0
selected:
    lui $2,0x25
    ori $2,$2,MB_LO
    addu $3,$3,$2
    lw $2,0x10($4)
    lui $1,0x8000
    ori $1,$1,0x1201
    bne $2,$1,invalid
    lw $2,0x30($4)
    addiu $1,$0,0x840
    bne $2,$1,invalid
    lw $2,0x28($4)
    bltz $2,invalid
    nop
    addiu $29,$29,-0x60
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
    move $20,$3
    .word WAIT
    move $4,$2
    bltz $2,exit
    nop
    /* Non-blocking fast path (cobra_fast_path.S, host-installed at 0xC0080):
     * returns here when it does not take the request, or straight to unlock
     * with result 0 when it does. */
    jal 0x000c0080
    nop
resume:
    lw $2,24($20)
    bne $2,$0,retain_fault
    lw $2,0($20)
    lw $3,4($20)
    bne $2,$3,retain_fault
    addiu $2,$2,1
    beq $2,$0,retain_fault
    sw $17,8($20)
    sw $18,12($20)
    sw $19,16($20)
    sync
    sw $2,0($20)
    move $17,$2
    lw $4,28($20)
    bgez $4,arm
    addiu $3,$0,0x40
    lui $4,0x25
    ori $4,$4,MB_LO+72
    syscall
    bltz $2,retain_fault
    sw $2,28($20)
arm:
    lw $2,4($20)
    beq $2,$17,done
    lw $5,32($20)
    lui $4,TICK_HI
    ori $4,$4,TICK_LO
    .word ALARM
    move $6,$20
    bltz $2,retain_fault
    lw $4,28($20)
    .word WAIT
    nop
    bltz $2,retain_fault
    lw $3,4($20)
    bne $3,$17,retain_fault
done:
    sync
    b unlock
    lw $19,20($20)
retain_fault:
    addiu $2,$0,-1
    sw $2,24($20)
retained:
    .word SLEEP
    addiu $4,$0,1000
    b retained
unlock:
    lw $4,0x28($16)
    .word SIGNAL
    nop
    bltz $2,retain_fault
    move $2,$19
exit:
    ld $31,0x50($29)
    ld $16,0x40($29)
    ld $17,0x30($29)
    ld $18,0x20($29)
    ld $19,0x10($29)
    ld $20,0($29)
    jr $31
    addiu $29,$29,0x60
invalid:
    jr $31
    addiu $2,$0,-1
/* Timer alarm handler, called by the game's timer library in interrupt
 * context: a0 id, a1 scheduled, a2 actual, a3 record. Returns the bus clocks
 * until the next call, or 0 to free the alarm: the same contract as the
 * handler of Cobra's own timed sleep (EX 0x178318). */
handler:
    lw $8,0($7)
    lw $9,4($7)
    beq $8,$9,wake
    lui $2,TICK_HI
    jr $31
    ori $2,$2,TICK_LO
wake:
    lw $4,28($7)
    addiu $3,$0,-0x43
    syscall
    sync
    .word 0x42000038
    jr $31
    move $2,$0
