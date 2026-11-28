/* GT3 USA 1.10 disposable late-worker PFIM entry experiment.
 * Append to native_adapter.S, cooperative-stop build only.
 * Starts callback worker on FIRST actual PFIM call, not the possibly
 * already-executed original driver-initialization path.
 * Tail-calls scoped rpc_call with all original guest args, stack and RA.
 * NOT a production installation or a safe hot-unload mechanism.
 */
#if !GT3_COOPERATIVE_STOP
#error late_worker_pfim requires GT3_COOPERATIVE_STOP=1
#endif
.set noreorder
.set noat
.text
.globl native_pfim_late_entry
native_pfim_late_entry:
    addiu $29,$29,-0x80
    sd $31,0x70($29)
    sd $4,0x10($29)
    sd $5,0x18($29)
    sd $6,0x20($29)
    sd $7,0x28($29)
    sd $8,0x30($29)
    sd $9,0x38($29)
    sd $10,0x40($29)
    sd $11,0x48($29)
    load_mailbox $12
    lw $13,0xb04($12)
    bne $13,$0,late_resume_original_rpc
    nop
    /* Claim STARTING before GT3's helper can schedule the worker. */
    addiu $13,$0,2
    sw $13,0xb04($12)
    sync
    la $4,native_worker
    move $5,$0
    addiu $6,$0,16
    load_mailbox $7
    addiu $7,$7,0x2000
    jal 0x00269c30
    addiu $8,$0,0x4000
    load_mailbox $12
    sw $2,0xb14($12)
    bgtz $2,late_resume_original_rpc
    nop
    addiu $13,$0,4
    sw $13,0xb04($12)
    sync
late_resume_original_rpc:
    ld $31,0x70($29)
    ld $4,0x10($29)
    ld $5,0x18($29)
    ld $6,0x20($29)
    ld $7,0x28($29)
    ld $8,0x30($29)
    ld $9,0x38($29)
    ld $10,0x40($29)
    ld $11,0x48($29)
    addiu $29,$29,0x80
    /* Restore original stack argument at 0($sp) before rpc_call reads it. */
    j rpc_call
    nop
