/* Disposable GT3 USA 1.10 native-owned RPC and worker reaper probe.
 * APPEND to research/gt3/guest/native_adapter.S before assembly.
 * The real adapter remains at allocation+0; this controlled harness starts
 * at allocation+0x800. No native game's RPC call sites are patched here.
 * On failure it loops: terminate the disposable emulator, do not free.
 */
.org 0x800
.globl probe_entry
probe_entry:
    addiu $29,$29,-0x80
    sd $31,0x60($29)
    sd $16,0x40($29)
    sd $17,0x50($29)
    sw $0,0($29)
    load_mailbox $16
    addiu $17,$16,0xb20
    addiu $13,$0,1
    sw $13,0($17)
    sync
    move $4,$0
    move $5,$0
    move $6,$0
    move $7,$0
    move $8,$0
    move $9,$0
    move $10,$0
    move $11,$0
    jal rpc_call
    nop
    sw $2,4($17)
    addiu $13,$0,-1
    bne $2,$13,probe_bad
    nop
    move $4,$0
    jal rpc_check
    nop
    sw $2,8($17)
    addiu $13,$0,-1
    bne $2,$13,probe_bad
    nop
    lui $4,0x004a
    ori $4,$4,0xb1a8
    jal rpc_check
    nop
    sw $2,12($17)
    bne $2,$0,probe_bad
    nop
    la $4,probe_callback
    jal callback_pump
    nop
    sw $2,16($17)
    bne $2,$0,probe_bad
    nop
    jal native_ignore
    nop
    sw $2,20($17)
    bne $2,$0,probe_bad
    nop
    /* PFIM async eight-byte control message. */
    lui $13,0x1122
    ori $13,$13,0x3344
    sw $13,0xc00($16)
    lui $13,0x5566
    ori $13,$13,0x7788
    sw $13,0xc04($16)
    addiu $13,$0,2
    sw $13,0($17)
    sync
    lui $4,0x004a
    ori $4,$4,0xb1a8
    move $5,$0
    addiu $6,$0,1
    addiu $7,$16,0xc00
    addiu $8,$0,8
    move $9,$0
    move $10,$0
    move $11,$0
    sw $0,0($29)
    jal rpc_call
    nop
    sw $2,24($17)
    bne $2,$0,probe_bad
    nop
    addiu $13,$0,3
    sw $13,0($17)
    sync
probe_wait_pfim:
    lw $13,24($16)
    lw $14,4($16)
    beq $13,$14,probe_pfim_completed
    nop
    jal 0x00269ba0
    nop
    b probe_wait_pfim
    nop
probe_pfim_completed:
    lui $4,0x004a
    ori $4,$4,0xb1a8
    jal rpc_check
    nop
    sw $2,28($17)
    bne $2,$0,probe_bad
    nop
    lw $13,0($16)
    bne $13,$0,probe_bad
    nop
    /* PFWE event is published by host into the owned mailbox. */
    addiu $13,$0,4
    sw $13,0($17)
    sync
probe_wait_pfwe:
    lw $13,0xa00($16)
    addiu $14,$0,1
    beq $13,$14,probe_process_pfwe
    nop
    jal 0x00269ba0
    nop
    b probe_wait_pfwe
    nop
probe_process_pfwe:
    la $4,probe_callback
    jal callback_pump
    nop
    sw $2,32($17)
    addiu $13,$0,1
    bne $2,$13,probe_bad
    nop
    lw $13,0xa00($16)
    bne $13,$0,probe_bad
    nop
    /* PFIS: async send 124 bytes, reply 992 bytes. */
    addiu $13,$0,5
    sw $13,0($17)
    sync
    lui $4,0x004a
    ori $4,$4,0xb1d0
    lui $5,0x8000
    ori $5,$5,0x0001
    addiu $6,$0,1
    addiu $7,$16,0xc00
    addiu $8,$0,124
    addiu $9,$16,-0x1000
    addiu $9,$9,0x7000
    addiu $10,$0,992
    move $11,$0
    sw $0,0($29)
    jal rpc_call
    nop
    sw $2,36($17)
    bne $2,$0,probe_bad
    nop
    addiu $13,$0,6
    sw $13,0($17)
    sync
probe_wait_pfis:
    lw $13,0x518($16)    /* slot1 reply_id: 0x500+24, NOT 0x524 */
    lw $14,0x504($16)
    beq $13,$14,probe_pfis_completed
    nop
    jal 0x00269ba0
    nop
    b probe_wait_pfis
    nop
probe_pfis_completed:
    lui $4,0x004a
    ori $4,$4,0xb1d0
    jal rpc_check
    nop
    sw $2,40($17)
    bne $2,$0,probe_bad
    nop
    lw $13,0x500($16)
    bne $13,$0,probe_bad
    nop
    addiu $14,$16,-0x1000
    addiu $14,$14,0x7000
    lw $13,0($14)
    sw $13,44($17)
    lw $13,988($14)
    sw $13,48($17)
    /* Start the actual adapter cooperative worker using GT3's helper.
     * Owned stack = allocation +0x3000 .. +0x7000. */
    la $4,native_worker
    move $5,$0
    addiu $6,$0,16
    addiu $7,$16,0x2000
    addiu $8,$0,0x4000
    jal 0x00269c30
    nop
    sw $2,0xb70($16)
    blez $2,probe_bad
    nop
probe_wait_worker_ready:
    lw $13,0xb04($16)
    addiu $14,$0,1
    bne $13,$14,probe_wait_ready_yield
    nop
    lw $13,0xb08($16)
    sltiu $14,$13,2
    beq $14,$0,probe_worker_ready
    nop
probe_wait_ready_yield:
    jal 0x00269ba0
    nop
    b probe_wait_worker_ready
    nop
probe_worker_ready:
    addiu $13,$0,7
    sw $13,0($17)
    sync
probe_wait_stop:
    lw $13,0xb0c($16)
    bne $13,$0,probe_wait_dormant
    nop
    jal 0x00269ba0
    nop
    b probe_wait_stop
    nop
probe_wait_dormant:
    /* Retail EE ReferThreadStatus may return the actual thread state.
     * Require THS_DORMANT=0x10, not the worker's pre-exit mailbox flag. */
    lw $4,0xb70($16)
    addiu $5,$16,-0x1000
    addiu $5,$5,0x7400
    jal 0x00285b60
    nop
    sw $2,0xb74($16)
    addiu $14,$16,-0x1000
    addiu $14,$14,0x7400
    lw $13,0($14)
    sw $13,0xb78($16)
    bltz $2,probe_bad
    nop
    addiu $14,$0,16
    beq $13,$14,probe_reap
    nop
    jal 0x00269ba0
    nop
    b probe_wait_dormant
    nop
probe_reap:
    lw $4,0xb70($16)
    jal 0x00285a70
    nop
    sw $2,0xb7c($16)
    bltz $2,probe_bad
    nop
    /* DeleteThread returned the thread ID in tested US BIOS.
     * A subsequent ReferThreadStatus must report zero/absent. */
    addiu $5,$16,-0x1000
    addiu $5,$5,0x7400
    lui $13,0xdeaf
    ori $13,$13,0xbeef
    sw $13,0($5)
    lw $4,0xb70($16)
    jal 0x00285b60
    nop
    sw $2,0xb80($16)
    bne $2,$0,probe_bad
    nop
    addiu $14,$16,-0x1000
    addiu $14,$14,0x7400
    lw $13,0($14)
    sw $13,0xb84($16)
    bne $13,$0,probe_bad
    nop
    addiu $13,$0,8
    sw $13,0($17)
    sync
probe_wait_host_verify:
    lw $13,0xb6c($16)
    bne $13,$0,probe_verified
    nop
    jal 0x00269ba0
    nop
    b probe_wait_host_verify
    nop
probe_verified:
    ld $31,0x60($29)
    ld $16,0x40($29)
    ld $17,0x50($29)
    jr $31
    addiu $29,$29,0x80
probe_callback:
    load_mailbox $12
    sw $4,0xb60($12)
    sw $6,0xb64($12)
    lw $13,0($5)
    sw $13,0xb68($12)
    jr $31
    move $2,$0
probe_bad:
    addiu $13,$0,0x7f
    sw $13,0($17)
    sync
probe_fail_loop:
    jal 0x00269ba0
    nop
    b probe_fail_loop
    nop
