/* Original R5900 mailbox adapter. Register ABI matches GT3 sceSifCallRpc:
 * $4 client, $5 selector, $6 flags, $7 send, $8 send size,
 * $9 receive, $10 receive size, $11 callback (must be zero), stack arg zero.
 * Two independent slots. Host never follows guest pointers. */
.set noreorder
.set noat
.text
.globl rpc_call, rpc_check, callback_pump
/* slot offsets: state 0, id 4, selector 8, sendlen 12, recvlen 16,
 * result 20, reply_id 24, guest receive pointer 28, send 32, reply 160.
 * state (guest-owned): 0 idle, 1 request, 4 poisoned. Host publishes
 * reply_id last; guest never depends on host changing state. */
#ifndef MAILBOX_HI
#define MAILBOX_HI 0x0011
#endif
/* Optional experimental stop contract. Disabled for the original PoC build. */
#ifndef GT3_COOPERATIVE_STOP
#define GT3_COOPERATIVE_STOP 0
#endif
#ifndef MAILBOX_LO
#define MAILBOX_LO 0
#endif
/* Keep legacy aligned builds byte-identical. Other allocations need both
 * halves of the mailbox address, independent of the code load address. */
.macro load_mailbox reg
    lui \reg, MAILBOX_HI
#if MAILBOX_LO != 0
    ori \reg, \reg, MAILBOX_LO
#endif
.endm
rpc_call:
    load_mailbox $12
#if GT3_COOPERATIVE_STOP
    /* Reject new guest RPC calls after shutdown is requested. */
    lw $13,0xb0c($12)
    bne $13,$0,rpc_invalid
    nop
#endif
    lui $13, 0x004a
    ori $13,$13,0xb1a8
    beq $4,$13,1f
    nop
    lui $13,0x004a
    ori $13,$13,0xb1d0
    bne $4,$13,rpc_invalid
    nop
    addiu $12,$12,0x500
    addiu $13,$0,124
    bne $8,$13,rpc_invalid
    addiu $13,$0,992
    bne $10,$13,rpc_invalid
    nop
    beq $9,$0,rpc_invalid
    nop
    b 2f
    nop
1:  bne $10,$0,rpc_invalid
    nop
    srl $13,$5,30
    bne $13,$0,3f
    addiu $13,$0,8
    bne $8,$13,rpc_invalid
    nop
    b 2f
    nop
3:  bne $8,$0,rpc_invalid
    nop
2:  bne $11,$0,rpc_invalid
    nop
    lw $13,0($29)
    bne $13,$0,rpc_invalid
    nop
    sltiu $13,$6,2
    beq $13,$0,rpc_invalid
    nop
    lw $13,0($12)
#if GT3_COOPERATIVE_STOP
    /* Real stock GT3 sends PFIM 0x40000000 asynchronously and can abandon
     * the completion without another sceSifCheckStatRpc. An already
     * successful, host-published PFIM control reply has NO guest receive
     * buffer to preserve: retire it on the next PFIM call, not PFIS.
     * Never reclaim a pending / poisoned / failed / mismatched reply. */
    beq $13,$0,51f
    nop
    lui $14,0x004a
    ori $14,$14,0xb1a8
    bne $4,$14,rpc_invalid
    nop
    addiu $14,$0,1
    bne $13,$14,rpc_invalid
    nop
    sync
    lw $13,4($12)
    lw $14,24($12)
    bne $13,$14,rpc_invalid
    nop
    lw $13,20($12)
    bne $13,$0,rpc_poison
    nop
    sync
    sw $0,0($12)
    sync
51:
#else
    bne $13,$0,rpc_invalid
    nop
#endif
    lw $13,4($12)
    addiu $13,$13,1
    bltz $13,rpc_poison
    nop
    sw $13,4($12)
    sw $5,8($12)
    sw $8,12($12)
    sw $10,16($12)
    sw $9,28($12)
    sw $0,24($12)
    addiu $14,$12,32
    beq $8,$0,5f
    nop
    beq $7,$0,rpc_poison
    nop
4:  lbu $15,0($7)
    sb $15,0($14)
    addiu $7,$7,1
    addiu $8,$8,-1
    bne $8,$0,4b
    addiu $14,$14,1
5:
#if GT3_COOPERATIVE_STOP
    /* A stop can arrive while the payload is being copied. Do not publish
     * that request if stop was already visible at this second gate. */
    load_mailbox $14
    lw $13,0xb0c($14)
    bne $13,$0,rpc_invalid
    nop
#endif
    sync
    addiu $13,$0,1
    sw $13,0($12)
    sync
    bne $6,$0,rpc_ok
    nop
    /* synchronous completion: return directly to original caller, no SIF
     * request or kernel semaphore was allocated. Bounded iteration timeout;
     * optional yield callback must be supplied by a future GT3 integration. */
    addiu $29,$29,-48
    sd $31,0($29)
    sd $16,16($29)
    sd $17,32($29)
    move $16,$12
    addiu $17,$0,5000
6:  lw $13,24($16)
    lw $14,4($16)
    beq $13,$14,91f
    nop
    jal 0x00269ba0
    nop
    addiu $17,$17,-1
    bne $17,$0,6b
    nop
    move $12,$16
    ld $31,0($29)
    ld $16,16($29)
    ld $17,32($29)
    b rpc_poison
    addiu $29,$29,48
91: move $12,$16
    ld $31,0($29)
    ld $16,16($29)
    ld $17,32($29)
    b rpc_finish
    addiu $29,$29,48
rpc_poison:
    addiu $13,$0,4
    sw $13,0($12)
    sync
rpc_invalid:
    jr $31
    addiu $2,$0,-1
rpc_ok:
    jr $31
    move $2,$0
/* CheckStatRpc adapter: busy=1, finished=0; copy reply before clearing state.
 * Error is retained in result word; next rpc_call refuses poisoned slot. */
rpc_check:
    load_mailbox $12
    lui $13,0x004a
    ori $13,$13,0xb1a8
    beq $4,$13,7f
    nop
    lui $13,0x004a
    ori $13,$13,0xb1d0
    bne $4,$13,rpc_invalid
    nop
    addiu $12,$12,0x500
7:  lw $13,0($12)
    beq $13,$0,rpc_ok
    addiu $14,$0,1
    bne $13,$14,8f
    nop
    lw $13,24($12)
    lw $14,4($12)
    beq $13,$14,rpc_finish_check
    nop
8:  jr $31
    addiu $2,$0,1
rpc_finish_check:
    /* finish returns native result; check reports not busy even on error. */
    addiu $29,$29,-16
    sd $31,0($29)
    jal rpc_finish
    nop
    ld $31,0($29)
    addiu $29,$29,16
    jr $31
    move $2,$0
rpc_finish:
    sync
    lw $13,0($12)
    addiu $14,$0,1
    bne $13,$14,rpc_poison
    nop
    lw $13,4($12)
    lw $14,24($12)
    bne $13,$14,rpc_poison
    nop
    lw $8,16($12)
    lw $9,28($12)
    addiu $14,$12,160
    beq $8,$0,11f
    nop
10: lbu $15,0($14)
    sb $15,0($9)
    addiu $14,$14,1
    addiu $8,$8,-1
    bne $8,$0,10b
    addiu $9,$9,1
11: lw $2,20($12)
    sync
    sw $0,0($12)
    sync
    jr $31
    nop
/* PFWE pump: $4 callback function pointer (guest only). Call from a separate
 * guest worker, outside original driver locks. Host publishes one event at a
 * time at 0x00110a00. Guest invokes callback(selector, payload, length). */
callback_pump:
#if GT3_EXPERIMENTAL_PFWE_ACK
    j pfwe_ack_pump
    nop
#endif
    load_mailbox $12
    addiu $12,$12,0xa00
    lw $13,0($12)
    addiu $14,$0,1
    bne $13,$14,rpc_ok
    nop
    sync
    addiu $29,$29,-32
    sd $31,16($29)
    sw $12,24($29)
    move $25,$4
    lw $4,4($12)
    lw $6,8($12)
    addiu $5,$12,16
    jalr $25
    nop
    lw $12,24($29)
    ld $31,16($29)
    addiu $29,$29,32
    sync
    sw $0,0($12)
    sync
    jr $31
    addiu $2,$0,1

/* Native integration: keep real SIF server registered but ignore physical
 * callbacks; only the dedicated worker invokes original PFWE handler. */
.globl native_ignore, native_bind, native_worker
native_ignore:
    jr $31
    move $2,$0
native_bind:
    addiu $29,$29,-32
    sd $31,16($29)
    jal 0x0026e530
    nop
    load_mailbox $12
    lw $13,0xb04($12)
    bne $13,$0,93f
    nop
#if GT3_COOPERATIVE_STOP
    /* Claim STARTING before invoking GT3's CreateThread/StartThread helper.
     * Prevents sequential repeated bind calls during startup; concurrent EE
     * callers still need a real guest-side serialization boundary. */
    addiu $13,$0,2
    sw $13,0xb04($12)
    sync
#endif
    la $4,native_worker
    move $5,$0
    addiu $6,$0,16
    load_mailbox $7
    addiu $7,$7,0x2000
    jal 0x00269c30
    addiu $8,$0,0x4000
#if GT3_COOPERATIVE_STOP
    /* GT3 helper returns CreateThread/StartThread ID; record it for a
     * future non-worker reaper. This is NOT evidence the worker has exited. */
    load_mailbox $12
    sw $2,0xb14($12)
    sync
    bgtz $2,93f
    nop
    /* An invalid thread ID cannot qualify a running worker. Leave the
     * mailbox poisoned instead of implicitly trying to start another. */
    addiu $13,$0,4
    sw $13,0xb04($12)
    sync
#endif
93: ld $31,16($29)
    jr $31
    addiu $29,$29,32
native_worker:
#if GT3_EXPERIMENTAL_PFWE_HANDOFF
    /* Separate disposable late-registration experiment. Never publish
     * worker readiness before the guest-owned handoff has completed. */
    jal pfwe_handoff_wait
    nop
    bnez $2,90f
    nop
    load_mailbox $12
    addiu $13,$0,4
    sw $13,0xb04($12)
    sync
    jal 0x00285a90
    nop
89: b 89b
    nop
90:
#if GT3_EXPERIMENTAL_PFWE_ACK
    load_mailbox $12
    lui $13,GT3_GENERATION_HI
    ori $13,$13,GT3_GENERATION_LO
    sw $13,0xb18($12)
    sync
#endif
#endif
    load_mailbox $12
    lui $13,0x504c
    ori $13,$13,0x4e4b
    sw $13,0xb00($12)
    addiu $13,$0,1
#if GT3_COOPERATIVE_STOP
    /* +b0c stop request (host), +b10 phase (guest), +b14 thread ID.
     * Phases 1 running, 2 draining, 3 ExitThread attempted, 4 failure.
     * Phase 3 is NOT a thread-termination or memory-free acknowledgement.
     * Initialize stop+phase BEFORE publishing ready, avoiding a lost stop. */
    sw $0,0xb0c($12)
    sw $13,0xb10($12)
    sync
#endif
    sw $13,0xb04($12)
94:
#if GT3_COOPERATIVE_STOP
    load_mailbox $12
    lw $13,0xb0c($12)
    bne $13,$0,95f
    nop
#endif
    lui $4,0x0026
    ori $4,$4,0xe5c0
    jal callback_pump
    nop
    load_mailbox $12
    lw $13,0xb08($12)
    addiu $13,$13,1
    sw $13,0xb08($12)
    jal 0x00269ba0
    nop
    b 94b
    nop
#if GT3_COOPERATIVE_STOP
95: /* On shutdown request, stop initiating new RPC work, but execute
     * an already-published PFWE event before exiting. Otherwise a pending
     * event would keep its state word set forever and deadlock shutdown.
     * Host MUST stop publishing new events before requesting shutdown. */
    addiu $13,$0,2
    sw $13,0xb10($12)
    lw $13,0xa00($12)
    beq $13,$0,98f
    nop
    lui $4,0x0026
    ori $4,$4,0xe5c0
    jal callback_pump
    nop
    b 94b
    nop
98: lw $13,0($12)
    beq $13,$0,99f
    nop
    /* During controlled shutdown, a completed successful PFIM control
     * request may never be polled by retail. Host must stop publishing new
     * requests before signalling stop. Never discard PFIS receive bytes. */
    addiu $14,$0,1
    bne $13,$14,96f
    nop
    sync
    lw $13,4($12)
    lw $14,24($12)
    bne $13,$14,96f
    nop
    lw $13,20($12)
    bne $13,$0,96f
    nop
    sync
    sw $0,0($12)
    sync
99: lw $13,0x500($12)
    bne $13,$0,96f
    nop
    lw $13,0xa00($12)
    bne $13,$0,96f
    nop
    /* ExitThread (original-core syscall veneer 0x00285a90) leaves a
     * dormant, undeleted thread. A separate guest controller must verify
     * nonrunning status, call DeleteThread, restore hooks, and only then
     * free the arena. Host/PINE alone cannot prove any of those steps. */
    addiu $13,$0,3
    sw $13,0xb10($12)
    sync
    jal 0x00285a90
    nop
    load_mailbox $12
    addiu $13,$0,4
    sw $13,0xb10($12)
    sync
97: b 97b
    nop
96: jal 0x00269ba0
    nop
    b 94b
    nop
#endif
